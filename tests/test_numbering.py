from datetime import date

import pytest

from app.invoice_storage import save_invoice
from app.models import Invoice
from app.invoice_numbering import IssuedInvoiceRegistry, next_invoice_number


def test_automatic_numbering(tmp_path):
    registry = IssuedInvoiceRegistry(tmp_path / "registry.json")
    assert next_invoice_number(2026, registry) == "2026-0001"
    registry.register("u1", "2026-0001", __import__("datetime").date(2026, 1, 1),
                      tmp_path / "a.json", tmp_path / "a.pdf")
    assert next_invoice_number(2026, registry) == "2026-0002"


def test_duplicate_detection(tmp_path):
    registry = IssuedInvoiceRegistry(tmp_path / "registry.json")
    registry.register("u1", "2026-0001", __import__("datetime").date(2026, 1, 1),
                      tmp_path / "a.json", tmp_path / "a.pdf")
    assert registry.contains_number("2026-0001")


def test_missing_registry_recovers_issued_invoices_without_modifying_files(tmp_path):
    invoice = Invoice(number="2026-0006", status="Vystavená", issue_date=date(2026, 3, 5))
    json_path = tmp_path / "2026-0006.json"
    pdf_path = tmp_path / "2026-0006.pdf"
    save_invoice(invoice, json_path)
    pdf_path.write_bytes(b"%PDF")
    original = json_path.read_bytes()
    registry = IssuedInvoiceRegistry(tmp_path / "registry.json")

    registry.initialize()

    assert registry.load() == [{
        "uuid": invoice.uuid, "number": invoice.number, "issue_date": "2026-03-05",
        "json_path": str(json_path), "pdf_path": str(pdf_path),
    }]
    assert json_path.read_bytes() == original
    assert next_invoice_number(2026, registry) == "2026-0007"


def test_recovery_rejects_duplicate_numbers_without_creating_registry(tmp_path):
    save_invoice(Invoice(number="2026-0001", status="Vystavená"), tmp_path / "a.json")
    save_invoice(Invoice(number="2026-0001", status="Vystavená"), tmp_path / "b.json")
    registry = IssuedInvoiceRegistry(tmp_path / "registry.json")

    with pytest.raises(ValueError, match="Duplicitní"):
        registry.initialize()
    assert not registry.path.exists()


def test_existing_registry_is_not_overwritten_and_invalid_registry_is_reported(tmp_path):
    registry = IssuedInvoiceRegistry(tmp_path / "registry.json")
    registry.path.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="platný formát"):
        registry.initialize()
    assert registry.path.read_text(encoding="utf-8") == "{}"
