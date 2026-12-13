from decimal import Decimal, ROUND_HALF_UP

from app.models import Invoice, InvoiceTotals


CENT = Decimal("0.01")


def round_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def item_net_total(quantity: Decimal, unit_price: Decimal) -> Decimal:
    return round_money(quantity * unit_price)


def calculate_invoice(invoice: Invoice) -> InvoiceTotals:
    net = Decimal("0")
    vat_total = Decimal("0")
    gross = Decimal("0")
    recap: dict[str, Decimal] = {}

    if not invoice.supplier.vat_payer:
        net = round_money(sum((item_net_total(i.quantity, i.unit_price) for i in invoice.items), Decimal("0")))
        return InvoiceTotals(net_total=net, vat_total=Decimal("0"), gross_total=net, vat_recap={})

    for item in invoice.items:
        item_net = item_net_total(item.quantity, item.unit_price)
        net += item_net
        vat = round_money(item_net * item.vat_rate / Decimal("100"))
        vat_total += vat
        rate_key = f"{item.vat_rate.quantize(Decimal('1'))}%"
        recap[rate_key] = recap.get(rate_key, Decimal("0")) + vat

    net = round_money(net)
    vat_total = round_money(vat_total)
    gross = round_money(net + vat_total)
    return InvoiceTotals(net_total=net, vat_total=vat_total, gross_total=gross,
                         vat_recap={k: round_money(v) for k, v in recap.items()})
