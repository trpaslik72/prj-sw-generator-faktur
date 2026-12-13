from decimal import Decimal

from app.calculations import calculate_invoice, item_net_total, round_money
from app.formatting import format_money
from app.models import Invoice, InvoiceItem, Supplier


def test_item_net_total():
    assert item_net_total(Decimal("0.5"), Decimal("600")) == Decimal("300.00")


def test_vat_calculation():
    invoice = Invoice(supplier=Supplier(vat_payer=True))
    invoice.items = [InvoiceItem(quantity=Decimal("1"), unit_price=Decimal("100"), vat_rate=Decimal("21"))]
    totals = calculate_invoice(invoice)
    assert totals.net_total == Decimal("100.00")
    assert totals.vat_total == Decimal("21.00")
    assert totals.gross_total == Decimal("121.00")


def test_non_vat_payer():
    invoice = Invoice(supplier=Supplier(vat_payer=False))
    invoice.items = [InvoiceItem(unit_price=Decimal("1250"))]
    totals = calculate_invoice(invoice)
    assert totals.gross_total == Decimal("1250.00")
    assert totals.vat_total == Decimal("0.00")


def test_round_and_format():
    assert round_money(Decimal("1.005")) == Decimal("1.01")
    assert format_money(Decimal("1250")) == "1 250,00 Kč"
