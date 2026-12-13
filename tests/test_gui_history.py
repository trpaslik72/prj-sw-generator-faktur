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
