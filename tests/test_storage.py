from app.calculations import calculate_invoice
from app.invoice_storage import load_invoice, save_invoice
from app.models import Customer, Invoice, InvoiceItem, Supplier


def test_json_round_trip(tmp_path):
    invoice = Invoice(
        supplier=Supplier(name="Dodavatel", vat_payer=True),
        customer=Customer(name="Zákazník"),
        items=[InvoiceItem(name="Kolo", quantity=__import__("decimal").Decimal("1.5"),
                           unit_price=__import__("decimal").Decimal("1250"), vat_rate=__import__("decimal").Decimal("21"))],
        number="2026-0042",
        variable_symbol="20260042",
    )
    invoice.totals = calculate_invoice(invoice)
    path = tmp_path / "invoice.json"
    save_invoice(invoice, path)
    loaded = load_invoice(path)
    assert loaded.uuid == invoice.uuid
    assert loaded.number == "2026-0042"
    assert loaded.items[0].quantity == invoice.items[0].quantity
    assert loaded.items[0].unit_price == invoice.items[0].unit_price
    assert loaded.totals.gross_total == __import__("decimal").Decimal("2268.75")
