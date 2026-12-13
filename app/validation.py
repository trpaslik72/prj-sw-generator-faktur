from datetime import date
from decimal import Decimal, InvalidOperation

from app.formatting import decimal_from_text
from app.models import Invoice
from app.qr_payment import validate_variable_symbol


def validate_invoice(invoice: Invoice, issuing: bool = False) -> list[str]:
    errors: list[str] = []
    if issuing:
        if not invoice.supplier.name:
            errors.append("Chybí název dodavatele.")
        if not invoice.customer.name:
            errors.append("Chybí název odběratele.")
        if not invoice.number:
            errors.append("Chybí číslo faktury.")
        if not invoice.issue_date:
            errors.append("Chybí datum vystavení.")
        if not invoice.due_date:
            errors.append("Chybí datum splatnosti.")
        if invoice.due_date and invoice.issue_date and invoice.due_date < invoice.issue_date:
            errors.append("Datum splatnosti nesmí předcházet datu vystavení.")
    if not invoice.items:
        errors.append("Faktura musí obsahovat alespoň jednu položku.")
    for index, item in enumerate(invoice.items, 1):
        if not item.name.strip():
            errors.append(f"Položka {index}: chybí název.")
        if item.quantity <= 0:
            errors.append(f"Položka {index}: množství musí být větší než nula.")
        if item.unit_price < 0:
            errors.append(f"Položka {index}: cena nesmí být záporná.")
    if issuing:
        error = validate_variable_symbol(invoice.variable_symbol)
        if error:
            errors.append(error)
    return errors
