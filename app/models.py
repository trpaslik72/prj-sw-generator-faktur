from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import uuid4


@dataclass
class Supplier:
    name: str = ""
    street: str = ""
    postal_code: str = ""
    city: str = ""
    ico: str = ""
    dic: str = ""
    phone: str = ""
    email: str = ""
    bank_account: str = ""
    bank_code: str = ""
    iban: str = ""
    vat_payer: bool = False
    logo_path: str = ""


@dataclass
class Customer:
    name: str = ""
    street: str = ""
    postal_code: str = ""
    city: str = ""
    ico: str = ""
    dic: str = ""


@dataclass
class InvoiceItem:
    name: str = ""
    quantity: Decimal = Decimal("1")
    unit: str = "ks"
    unit_price: Decimal = Decimal("0")
    vat_rate: Decimal = Decimal("21")

    @property
    def net_total(self) -> Decimal:
        from app.calculations import item_net_total
        return item_net_total(self.quantity, self.unit_price)


@dataclass
class InvoiceTotals:
    net_total: Decimal = Decimal("0")
    vat_total: Decimal = Decimal("0")
    gross_total: Decimal = Decimal("0")
    vat_recap: dict[str, Decimal] = field(default_factory=dict)


@dataclass
class Invoice:
    uuid: str = field(default_factory=lambda: str(uuid4()))
    format_version: str = "1.0"
    number: str = ""
    status: Literal["Rozpracovaná", "Vystavená"] = "Rozpracovaná"
    issue_date: date = field(default_factory=date.today)
    service_date: date | None = None
    due_date: date | None = None
    payment_method: Literal["Bankovní převod", "Hotově", "Platební karta"] = "Bankovní převod"
    variable_symbol: str = ""
    note: str = ""
    supplier: Supplier = field(default_factory=Supplier)
    customer: Customer = field(default_factory=Customer)
    items: list[InvoiceItem] = field(default_factory=list)
    vat_rates: tuple[Decimal, ...] = (Decimal("21"), Decimal("12"))
    totals: InvoiceTotals = field(default_factory=InvoiceTotals)
    source_path: str = ""

    @classmethod
    def new_draft(cls, supplier: Supplier, default_due_days: int = 14) -> "Invoice":
        from datetime import timedelta
        today = date.today()
        return cls(
            supplier=supplier,
            due_date=today + timedelta(days=default_due_days),
            variable_symbol="",
        )
