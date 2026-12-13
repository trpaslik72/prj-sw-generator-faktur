from datetime import date
from decimal import Decimal

from app.models import Customer, Invoice, InvoiceItem, Supplier
from app.validation import validate_invoice


def test_validation_item_and_customer():
    invoice = Invoice(
        supplier=Supplier(name="Cykloservis", iban="CZ6508000000190000000123"),
        customer=Customer(name="Zákazník"),
        issue_date=date.today(),
        due_date=date.today(),
        number="2026-0001",
        variable_symbol="20260001",
        items=[InvoiceItem(name="Servis", quantity=Decimal("1"), unit_price=Decimal("100"))],
    )
    assert validate_invoice(invoice, issuing=True) == []


def test_iban_is_optional():
    invoice = Invoice(
        supplier=Supplier(name="Cykloservis"),
        customer=Customer(name="Zákazník"),
        issue_date=date.today(),
        due_date=date.today(),
        number="2026-0002",
        variable_symbol="20260002",
        payment_method="Bankovní převod",
        items=[InvoiceItem(name="Servis", quantity=Decimal("1"), unit_price=Decimal("100"))],
    )
    assert not any("IBAN" in error for error in validate_invoice(invoice, issuing=True))
