from __future__ import annotations

import re
from decimal import Decimal
import qrcode


def validate_variable_symbol(value: str) -> str:
    if not value:
        return "Chybí variabilní symbol."
    if not value.isdigit():
        return "Variabilní symbol musí obsahovat pouze číslice."
    if len(value) > 10:
        return "Variabilní symbol může mít maximálně 10 číslic."
    return ""


def _mod97(number: str) -> int:
    remainder = 0
    for char in number:
        remainder = (remainder * 10 + int(char)) % 97
    return remainder


def czech_account_to_iban(account: str, bank_code: str) -> str:
    account_text = account.strip()
    if "/" in account_text:
        account_text, account_bank_code = account_text.rsplit("/", 1)
        bank_code = account_bank_code if not bank_code else bank_code
    parts = re.fullmatch(r"(?:(\d{1,6})-)?(\d{1,10})", account_text)
    if not parts or not bank_code.isdigit() or len(bank_code) != 4:
        raise ValueError("Neplatný český bankovní účet nebo kód banky.")
    prefix = parts.group(1) or "0"
    base = parts.group(2)
    bban = bank_code + prefix.zfill(6) + base.zfill(10)
    rearranged = bban + "123500"
    check = 98 - (_mod97(rearranged) % 97)
    return f"CZ{check:02d}{bban}"


def validate_iban(iban: str) -> bool:
    value = re.sub(r"\s+", "", iban).upper()
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]+", value):
        return False
    rearranged = value[4:] + value[:4]
    converted = "".join(str(ord(char) - 55) if char.isalpha() else char for char in rearranged)
    return _mod97(converted) == 1


def build_spd(iban: str, amount: Decimal, variable_symbol: str, message: str = "") -> str:
    if not validate_iban(iban):
        raise ValueError("Neplatný IBAN.")
    if amount <= 0:
        raise ValueError("Částka musí být větší než nula.")
    error = validate_variable_symbol(variable_symbol)
    if error:
        raise ValueError(error)
    text = f"SPD*1.0*ACC:{iban.replace(' ', '').upper()}*AM:{amount.quantize(Decimal('0.01')):.2f}*CC:CZK*X-VS:{variable_symbol}"
    if message:
        text += "*MSG:" + message.replace("*", " ").replace("\n", " ")
    return text


def create_qr(spd: str, box_size: int = 8) -> "qrcode.image.base.BaseImage":
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(spd)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white")
