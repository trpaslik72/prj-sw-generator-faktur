from app.invoice_numbering import IssuedInvoiceRegistry, next_invoice_number


def test_automatic_numbering(tmp_path):
    registry = IssuedInvoiceRegistry(tmp_path / "registry.json")
    assert next_invoice_number(2026, registry) == "2026-0001"
    registry.register("u1", "2026-0001", __import__("datetime").date(2026, 1, 1),
                      tmp_path / "a.json", tmp_path / "a.pdf")
    assert next_invoice_number(2026, registry) == "2026-0002"


def test_duplicate_detection(tmp_path):
    registry = IssuedInvoiceRegistry(tmp_path / "registry.json")
    registry.register("u1", "2026-0001", __import__("datetime").date(2026, 1, 1),
                      tmp_path / "a.json", tmp_path / "a.pdf")
    assert registry.contains_number("2026-0001")
