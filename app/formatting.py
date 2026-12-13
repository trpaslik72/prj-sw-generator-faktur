from decimal import Decimal


def decimal_from_text(text: str) -> Decimal:
    cleaned = text.strip().replace(" ", "").replace("\u00a0", "").replace(",", ".")
    return Decimal(cleaned or "0")


def format_decimal(value: Decimal) -> str:
    text = f"{value:.2f}".replace(".", ",")
    whole, fraction = text.rsplit(",", 1)
    whole = whole.lstrip("-")
    sign = "-" if text.startswith("-") else ""
    whole_with_spaces = ""
    for index, char in enumerate(reversed(whole)):
        if index and index % 3 == 0:
            whole_with_spaces = " " + whole_with_spaces
        whole_with_spaces = char + whole_with_spaces
    return f"{sign}{whole_with_spaces},{fraction}"


def format_money(value: Decimal) -> str:
    return f"{format_decimal(value)} Kč"
