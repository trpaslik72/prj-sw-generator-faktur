from decimal import Decimal

from app.qr_payment import build_spd, czech_account_to_iban, validate_iban, validate_variable_symbol


def test_czech_account_to_iban():
    iban = czech_account_to_iban("19-2000145399/0800", "0800")
    assert iban == "CZ6508000000192000145399"
    assert validate_iban(iban)


def test_account_and_bank_code_are_in_correct_iban_positions():
    iban = czech_account_to_iban("1946757113/0800", "0800")
    assert iban[4:8] == "0800"
    assert iban[14:] == "1946757113"
    assert validate_iban(iban)


def test_spd_string():
    iban = czech_account_to_iban("123456789/0100", "0100")
    spd = build_spd(iban, Decimal("1250"), "20260001")
    assert spd.startswith("SPD*1.0*")
    assert "*AM:1250.00*" in spd
    assert "*CC:CZK*" in spd
    assert spd.endswith("*X-VS:20260001")


def test_variable_symbol():
    assert validate_variable_symbol("20260001") == ""
    assert validate_variable_symbol("abc") != ""
