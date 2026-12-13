from types import SimpleNamespace

from app.gui import HistoryWindow


def test_selected_history_row_matches_selection():
    rows = [{"number": "2026-0001"}, {"number": "2026-0002"}]
    window = SimpleNamespace(table=SimpleNamespace(selection=lambda: ("1",)), rows=rows)

    assert HistoryWindow.selected_row(window) is rows[1]


def test_history_does_not_select_first_invoice_implicitly(monkeypatch):
    warnings = []
    monkeypatch.setattr("app.gui.messagebox.showwarning", lambda *args, **kwargs: warnings.append(args))
    window = SimpleNamespace(table=SimpleNamespace(selection=lambda: ()), rows=[{"number": "2026-0001"}])

    assert HistoryWindow.selected_row(window) is None
    assert warnings


def test_open_pdf_location_selects_the_selected_invoice(tmp_path, monkeypatch):
    pdf = tmp_path / "složka s mezerami" / "2026-0001.pdf"
    pdf.parent.mkdir()
    pdf.write_bytes(b"%PDF")
    calls = []
    monkeypatch.setattr("app.gui.subprocess.Popen", lambda args: calls.append(args))
    window = SimpleNamespace(selected_row=lambda: {"pdf_path": str(pdf)})

    HistoryWindow.open_pdf_location(window)

    assert calls == [["explorer.exe", "/select,", str(pdf.resolve())]]


def test_open_pdf_location_reports_missing_file(tmp_path, monkeypatch):
    warnings = []
    monkeypatch.setattr("app.gui.messagebox.showwarning", lambda *args, **kwargs: warnings.append(args))
    window = SimpleNamespace(selected_row=lambda: {"pdf_path": str(tmp_path / "missing.pdf")})

    HistoryWindow.open_pdf_location(window)

    assert warnings and warnings[0][0] == "Nenalezeno"


def test_open_pdf_location_reports_launch_error(tmp_path, monkeypatch):
    pdf = tmp_path / "invoice.pdf"
    pdf.touch()
    errors = []

    def fail(_args):
        raise OSError("explorer unavailable")

    monkeypatch.setattr("app.gui.subprocess.Popen", fail)
    monkeypatch.setattr("app.gui.messagebox.showerror", lambda *args, **kwargs: errors.append(args))
    window = SimpleNamespace(selected_row=lambda: {"pdf_path": str(pdf)})

    HistoryWindow.open_pdf_location(window)

    assert errors and "explorer unavailable" in errors[0][1]
