from types import SimpleNamespace

from app.gui import CykloFakturyApp
from app.models import Invoice, Supplier


def test_saving_settings_updates_logo_on_open_draft_without_replacing_supplier_snapshot():
    invoice = Invoice(
        status="Rozpracovaná",
        source_path="draft.json",
        supplier=Supplier(
            name="Historický název",
            logo_path="old-logo.png",
            bank_account="111111111",
            bank_code="0100",
        ),
    )
    configured_supplier = Supplier(
        name="Aktuální název",
        logo_path="saved-logo.png",
        bank_account="123456789",
        bank_code="0800",
    )
    label_updates = []
    app = SimpleNamespace(
        invoice=invoice,
        config_manager=SimpleNamespace(supplier=lambda: configured_supplier),
        supplier_label=SimpleNamespace(configure=lambda **kwargs: label_updates.append(kwargs)),
        mark_dirty=lambda: None,
    )

    CykloFakturyApp.refresh_supplier_settings(app)

    assert invoice.supplier.logo_path == "saved-logo.png"
    assert invoice.supplier.name == "Historický název"
    assert invoice.supplier.bank_account == "123456789"
    assert invoice.supplier.bank_code == "0800"
    assert label_updates
