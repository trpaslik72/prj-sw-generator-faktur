from copy import deepcopy
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.invoice_numbering import IssuedInvoiceRegistry
from app.invoice_storage import load_invoice, save_invoice
from app.issued_invoice_update import regenerate_issued_invoice
from app.models import Customer, Invoice, InvoiceItem, Supplier
from app.pdf_generator import generate_pdf
from app.gui import CykloFakturyApp
from app.qr_payment import build_spd, czech_account_to_iban


ASSET_DIR = Path(__file__).resolve().parents[1]


def create_issued_invoice(tmp_path: Path):
    issued_dir = tmp_path / "issued"
    issued_dir.mkdir()
    registry = IssuedInvoiceRegistry(tmp_path / "registry.json")
    invoice = Invoice(
        number="2026-0001",
        status="Vystavená",
        issue_date=date(2026, 3, 5),
        due_date=date(2026, 3, 19),
        variable_symbol="20260001",
        payment_method="Hotově",
        supplier=Supplier(name="Cykloservis"),
        customer=Customer(name="Zákazník"),
        items=[InvoiceItem(name="Servis", unit_price=Decimal("100"))],
    )
    json_path = issued_dir / "2026-0001.json"
    pdf_path = issued_dir / "2026-0001.pdf"
    invoice.source_path = str(json_path)
    save_invoice(invoice, json_path)
    generate_pdf(invoice, pdf_path, ASSET_DIR)
    registry.register(invoice.uuid, invoice.number, invoice.issue_date, json_path, pdf_path)
    return invoice, registry, registry.load()[0], issued_dir


def test_overwrite_regenerated_issued_invoice_keeps_number_and_registry_identity(tmp_path):
    invoice, registry, entry, issued_dir = create_issued_invoice(tmp_path)
    original_uuid = invoice.uuid
    invoice.items[0].unit_price = Decimal("250")

    updated = regenerate_issued_invoice(invoice, entry, registry, ASSET_DIR, issued_dir)

    loaded = load_invoice(Path(entry["json_path"]))
    assert updated.uuid == original_uuid
    assert updated.number == "2026-0001"
    assert loaded.items[0].unit_price == Decimal("250")
    assert Path(entry["pdf_path"]).read_bytes().startswith(b"%PDF")
    assert len(registry.load()) == 1
    assert registry.load()[0]["uuid"] == original_uuid


def test_new_number_keeps_original_issued_invoice_and_registers_corrected_copy(tmp_path):
    invoice, registry, entry, issued_dir = create_issued_invoice(tmp_path)
    original_json = Path(entry["json_path"]).read_bytes()
    invoice.items[0].unit_price = Decimal("250")

    updated = regenerate_issued_invoice(
        invoice, entry, registry, ASSET_DIR, issued_dir, new_number="2026-0002"
    )

    assert updated.uuid != entry["uuid"]
    assert updated.number == "2026-0002"
    assert updated.variable_symbol == "20260002"
    assert Path(entry["json_path"]).read_bytes() == original_json
    assert load_invoice(issued_dir / "2026-0002.json").items[0].unit_price == Decimal("250")
    assert {row["number"] for row in registry.load()} == {"2026-0001", "2026-0002"}


def test_failed_pdf_generation_does_not_change_existing_issued_files(tmp_path, monkeypatch):
    invoice, registry, entry, issued_dir = create_issued_invoice(tmp_path)
    json_path = Path(entry["json_path"])
    pdf_path = Path(entry["pdf_path"])
    original_json = json_path.read_bytes()
    original_pdf = pdf_path.read_bytes()
    invoice.items[0].unit_price = Decimal("250")

    def fail_generation(*_args, **_kwargs):
        raise OSError("test PDF failure")

    monkeypatch.setattr("app.issued_invoice_update.generate_pdf", fail_generation)
    with pytest.raises(OSError, match="test PDF failure"):
        regenerate_issued_invoice(invoice, entry, registry, ASSET_DIR, issued_dir)

    assert json_path.read_bytes() == original_json
    assert pdf_path.read_bytes() == original_pdf
    assert len(registry.load()) == 1
    assert not list(issued_dir.glob("*.tmp*"))


def test_registry_failure_rolls_back_new_invoice_outputs(tmp_path, monkeypatch):
    invoice, registry, entry, issued_dir = create_issued_invoice(tmp_path)
    original_json = Path(entry["json_path"]).read_bytes()
    original_pdf = Path(entry["pdf_path"]).read_bytes()

    def fail_registration(*_args, **_kwargs):
        raise OSError("test registry failure")

    monkeypatch.setattr(registry, "register", fail_registration)
    with pytest.raises(OSError, match="test registry failure"):
        regenerate_issued_invoice(
            invoice, entry, registry, ASSET_DIR, issued_dir, new_number="2026-0002"
        )

    assert Path(entry["json_path"]).read_bytes() == original_json
    assert Path(entry["pdf_path"]).read_bytes() == original_pdf
    assert not (issued_dir / "2026-0002.json").exists()
    assert not (issued_dir / "2026-0002.pdf").exists()
    assert len(registry.load()) == 1


def test_new_number_cannot_overwrite_existing_registered_invoice(tmp_path):
    invoice, registry, entry, issued_dir = create_issued_invoice(tmp_path)
    another_invoice = deepcopy(invoice)
    another_invoice.uuid = "another-uuid"
    another_invoice.number = "2026-0002"
    another_entry = {
        "uuid": another_invoice.uuid,
        "number": another_invoice.number,
        "json_path": str(issued_dir / "2026-0002.json"),
        "pdf_path": str(issued_dir / "2026-0002.pdf"),
    }
    registry.register(
        another_entry["uuid"], another_entry["number"], date(2026, 3, 6),
        Path(another_entry["json_path"]), Path(another_entry["pdf_path"]),
    )

    with pytest.raises(ValueError, match="již použité"):
        regenerate_issued_invoice(
            invoice, entry, registry, ASSET_DIR, issued_dir, new_number="2026-0002"
        )


@pytest.mark.parametrize("mode,update_supplier", [
    ("overwrite", False), ("overwrite", True), ("new", False), ("new", True),
])
def test_gui_regeneration_option_controls_saved_supplier_and_qr(tmp_path, monkeypatch, mode, update_supplier):
    invoice, registry, entry, issued_dir = create_issued_invoice(tmp_path)
    invoice.payment_method = "Bankovní převod"
    invoice.supplier.bank_account = "1946757113"
    invoice.supplier.bank_code = "0800"
    save_invoice(invoice, Path(entry["json_path"]))
    original_json = Path(entry["json_path"]).read_bytes()
    current_supplier = Supplier(name="Nový dodavatel", bank_account="123456789", bank_code="0100")
    spd_values = []

    def capture_spd(*args, **kwargs):
        spd = build_spd(*args, **kwargs)
        spd_values.append(spd)
        return spd

    monkeypatch.setattr("app.qr_payment.build_spd", capture_spd)
    monkeypatch.setattr("app.gui.IssuedEditChoiceWindow",
                        lambda *_args: SimpleNamespace(result=(mode, update_supplier)))
    monkeypatch.setattr("app.gui.messagebox.askyesno",
                        lambda title, *_args, **_kwargs: title == "Vystavit pod novým číslem")
    window = SimpleNamespace(
        invoice=invoice, editing_issued_entry=entry, registry=registry,
        asset_dir=ASSET_DIR, issued_dir=issued_dir,
        config_manager=SimpleNamespace(supplier=lambda: current_supplier),
        read_form=lambda: None, refresh_all=lambda: None, dirty=True,
    )

    assert CykloFakturyApp.regenerate_issued_invoice(window)

    output = issued_dir / ("2026-0002.json" if mode == "new" else "2026-0001.json")
    saved = load_invoice(output)
    expected_supplier = current_supplier if update_supplier else invoice.supplier
    assert saved.supplier == expected_supplier
    assert spd_values and f"ACC:{czech_account_to_iban(expected_supplier.bank_account, expected_supplier.bank_code)}" in spd_values[0]
    if mode == "new":
        assert Path(entry["json_path"]).read_bytes() == original_json


def test_supplier_is_not_changed_if_regeneration_fails(tmp_path, monkeypatch):
    invoice, registry, entry, issued_dir = create_issued_invoice(tmp_path)
    original_json = Path(entry["json_path"]).read_bytes()
    monkeypatch.setattr("app.gui.IssuedEditChoiceWindow",
                        lambda *_args: SimpleNamespace(result=("overwrite", True)))
    monkeypatch.setattr("app.gui.messagebox.showerror", lambda *_args, **_kwargs: None)

    def fail(*_args, **_kwargs):
        raise OSError("PDF error")

    monkeypatch.setattr("app.issued_invoice_update.generate_pdf", fail)
    window = SimpleNamespace(
        invoice=invoice, editing_issued_entry=entry, registry=registry,
        asset_dir=ASSET_DIR, issued_dir=issued_dir,
        config_manager=SimpleNamespace(supplier=lambda: Supplier(name="Nový dodavatel")),
        read_form=lambda: None, dirty=True,
    )

    assert not CykloFakturyApp.regenerate_issued_invoice(window)
    assert invoice.supplier.name == "Cykloservis"
    assert Path(entry["json_path"]).read_bytes() == original_json
    assert window.editing_issued_entry == entry
