from pathlib import Path
from decimal import Decimal
import re

from PIL import Image as PillowImage
from reportlab.platypus import Paragraph, Table

from app.calculations import calculate_invoice
from app.invoice_storage import load_invoice, save_invoice
from app.models import Customer, Invoice, InvoiceItem, Supplier
from app.pdf_generator import generate_pdf, get_font


def test_pdf_integration(tmp_path):
    invoice = Invoice(
        supplier=Supplier(
            name="Cykloservis",
            vat_payer=True,
            bank_account="123456789",
            bank_code="0100",
        ),
        customer=Customer(name="Jan Novák"),
        number="2026-0001",
        variable_symbol="20260001",
        items=[InvoiceItem(name="Výměna duše", quantity=Decimal("1"),
                           unit_price=Decimal("300"), vat_rate=Decimal("21"))],
    )
    invoice.totals = calculate_invoice(invoice)
    json_path = tmp_path / "invoice.json"
    save_invoice(invoice, json_path)
    loaded = load_invoice(json_path)
    pdf_path = tmp_path / "invoice.pdf"
    asset_dir = Path(__file__).resolve().parents[1]
    assert get_font(asset_dir) == "Czech"
    generate_pdf(loaded, pdf_path, asset_dir)
    assert pdf_path.exists()
    pdf_bytes = pdf_path.read_bytes()
    assert pdf_bytes.startswith(b"%PDF")
    assert b"/FontFile2" in pdf_bytes
    assert b"/ToUnicode" in pdf_bytes


def test_company_logo_is_embedded_in_pdf_header(tmp_path):
    logo_path = tmp_path / "logo.png"
    PillowImage.new("RGB", (400, 100), color="green").save(logo_path)
    invoice = Invoice(supplier=Supplier(name="Cykloservis", logo_path=str(logo_path)))
    pdf_path = tmp_path / "with-logo.pdf"

    generate_pdf(invoice, pdf_path, Path(__file__).resolve().parents[1])

    pdf_bytes = pdf_path.read_bytes()
    assert pdf_bytes.startswith(b"%PDF")
    assert b"/Subtype /Image" in pdf_bytes


def test_logo_header_is_added_only_once(tmp_path, monkeypatch):
    logo_path = tmp_path / "logo.png"
    PillowImage.new("RGB", (400, 100), color="green").save(logo_path)
    invoice = Invoice(supplier=Supplier(name="Cykloservis", logo_path=str(logo_path)))
    captured = {}

    class CapturingDocument:
        def __init__(self, *_args, **_kwargs):
            pass

        def build(self, story):
            captured["story"] = story

    monkeypatch.setattr("app.pdf_generator.SimpleDocTemplate", CapturingDocument)
    generate_pdf(invoice, tmp_path / "unused.pdf", Path(__file__).resolve().parents[1])

    header_tables = [
        flowable
        for flowable in captured["story"]
        if isinstance(flowable, Table)
        and any(
            isinstance(cell, Paragraph) and cell.getPlainText() == "FAKTURA"
            for row in flowable._cellvalues
            for cell in row
        )
    ]
    assert len(header_tables) == 1


def test_pdf_generates_qr_from_czech_bank_account(tmp_path):
    invoice = Invoice(
        supplier=Supplier(
            name="Cykloservis",
            bank_account="123456789",
            bank_code="0100",
        ),
        variable_symbol="20260001",
        items=[InvoiceItem(name="Servis", unit_price=Decimal("100"))],
    )
    pdf_path = tmp_path / "with-qr.pdf"

    generate_pdf(invoice, pdf_path, Path(__file__).resolve().parents[1])

    assert b"/Subtype /Image" in pdf_path.read_bytes()


def test_long_invoice_with_qr_and_special_characters_spans_pages(tmp_path):
    invoice = Invoice(
        supplier=Supplier(name="Kola & servis", bank_account="19-2000145399", bank_code="0800"),
        customer=Customer(name="Kolo <servis>"),
        number="2026-0001",
        variable_symbol="20260001",
        note="Děkujeme & přejeme pěkný den.",
        items=[InvoiceItem(name=f"Položka {i}\nČerná & modrá", unit_price=Decimal("100"))
               for i in range(80)],
    )
    pdf_path = tmp_path / "long-invoice.pdf"

    generate_pdf(invoice, pdf_path, Path(__file__).resolve().parents[1])

    pdf_bytes = pdf_path.read_bytes()
    assert len(re.findall(rb"/Type\s*/Page\b", pdf_bytes)) > 1
    assert b"/Subtype /Image" in pdf_bytes
    assert list(tmp_path.iterdir()) == [pdf_path]
