from __future__ import annotations

import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.models import Customer, Invoice, InvoiceItem, Supplier


def _decimal(value: Decimal | str) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def invoice_to_dict(invoice: Invoice) -> dict[str, Any]:
    return {
        "format_version": invoice.format_version,
        "uuid": invoice.uuid,
        "number": invoice.number,
        "status": invoice.status,
        "issue_date": invoice.issue_date.isoformat(),
        "service_date": invoice.service_date.isoformat() if invoice.service_date else None,
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "payment_method": invoice.payment_method,
        "variable_symbol": invoice.variable_symbol,
        "note": invoice.note,
        "supplier": {
            "name": invoice.supplier.name, "street": invoice.supplier.street,
            "postal_code": invoice.supplier.postal_code, "city": invoice.supplier.city,
            "ico": invoice.supplier.ico, "dic": invoice.supplier.dic,
            "phone": invoice.supplier.phone, "email": invoice.supplier.email,
            "bank_account": invoice.supplier.bank_account, "bank_code": invoice.supplier.bank_code,
            "iban": invoice.supplier.iban, "vat_payer": invoice.supplier.vat_payer,
            "logo_path": invoice.supplier.logo_path,
        },
        "customer": {
            "name": invoice.customer.name, "street": invoice.customer.street,
            "postal_code": invoice.customer.postal_code, "city": invoice.customer.city,
            "ico": invoice.customer.ico, "dic": invoice.customer.dic,
        },
        "items": [
            {
                "name": item.name,
                "quantity": str(item.quantity),
                "unit": item.unit,
                "unit_price": str(item.unit_price),
                "vat_rate": str(item.vat_rate),
            }
            for item in invoice.items
        ],
        "vat_rates": [str(rate) for rate in invoice.vat_rates],
        "totals": {
            "net_total": str(invoice.totals.net_total),
            "vat_total": str(invoice.totals.vat_total),
            "gross_total": str(invoice.totals.gross_total),
            "vat_recap": {key: str(value) for key, value in invoice.totals.vat_recap.items()},
        },
    }


def save_invoice(invoice: Invoice, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with temp.open("w", encoding="utf-8") as file:
        json.dump(invoice_to_dict(invoice), file, ensure_ascii=False, indent=4)
        file.flush()
        os.fsync(file.fileno())
    temp.replace(path)


def load_invoice(path: Path) -> Invoice:
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise ValueError("Kořen JSON musí být objekt.")
    if data.get("format_version") != "1.0":
        raise ValueError("Nepodporovaná verze datového formátu faktury.")
    required = ("uuid", "number", "status", "supplier", "customer", "items")
    missing = [key for key in required if key not in data]
    if missing:
        raise ValueError("Chybí povinná pole: " + ", ".join(missing))
    supplier_data = data["supplier"]
    customer_data = data["customer"]
    supplier = Supplier(**supplier_data)
    customer = Customer(**customer_data)
    items = [
        InvoiceItem(
            name=str(item["name"]),
            quantity=_decimal(item["quantity"]),
            unit=str(item["unit"]),
            unit_price=_decimal(item["unit_price"]),
            vat_rate=_decimal(item["vat_rate"]),
        )
        for item in data["items"]
    ]
    issue_date = date.fromisoformat(data["issue_date"])
    due_date = date.fromisoformat(data["due_date"]) if data.get("due_date") else None
    service_date = date.fromisoformat(data["service_date"]) if data.get("service_date") else None
    invoice = Invoice(
        uuid=str(data["uuid"]),
        number=str(data["number"]),
        status=data["status"],
        issue_date=issue_date,
        service_date=service_date,
        due_date=due_date,
        payment_method=data["payment_method"],
        variable_symbol=str(data.get("variable_symbol", "")),
        note=str(data.get("note", "")),
        supplier=supplier,
        customer=customer,
        items=items,
        vat_rates=tuple(_decimal(value) for value in data.get("vat_rates", [21, 12]))
    )
    invoice.source_path = str(path)
    from app.calculations import calculate_invoice
    invoice.totals = calculate_invoice(invoice)
    return invoice
