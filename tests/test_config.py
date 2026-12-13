from PIL import Image as PillowImage
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import pytest

from app.config import ConfigManager
from app.gui import CykloFakturyApp
from app.invoice_numbering import IssuedInvoiceRegistry, next_invoice_number


def test_logo_is_copied_to_stable_app_data_location(tmp_path):
    source = tmp_path / "temporary-build-folder" / "company-logo.png"
    source.parent.mkdir()
    PillowImage.new("RGB", (20, 10), color="blue").save(source)
    manager = ConfigManager(config_path=tmp_path / "appdata" / "config.json")

    stored = manager.store_logo(source)
    source.unlink()

    assert stored.is_file()
    with PillowImage.open(stored) as image:
        assert image.size == (20, 10)


def test_changing_directories_uses_separate_history_and_numbering(tmp_path):
    manager = ConfigManager(config_path=tmp_path / "config.json", data_dir=tmp_path / "old")
    config = manager.default()
    old_registry = IssuedInvoiceRegistry(tmp_path / "old" / "Vystavene" / "registry.json")
    old_registry.register("old-id", "2026-0001", date(2026, 1, 1), tmp_path / "old.json", tmp_path / "old.pdf")
    drafts, issued = tmp_path / "new" / "drafts", tmp_path / "new" / "issued"

    manager.set_invoice_directories(config, str(drafts), str(issued))
    manager.save(config)
    loaded = manager.load()
    registry = IssuedInvoiceRegistry(Path(loaded["directories"]["issued"]) / "registry.json")
    registry.initialize()

    assert Path(loaded["directories"]["drafts"]) == drafts
    assert Path(loaded["directories"]["issued"]) == issued
    assert "registry" not in loaded["directories"]
    assert not registry.contains_number("2026-0001")
    assert next_invoice_number(2026, registry) == "2026-0001"
    assert old_registry.contains_number("2026-0001")
    assert drafts.is_dir() and issued.is_dir()
    manager.set_invoice_directories(loaded, str(drafts), str(old_registry.path.parent))
    restored = IssuedInvoiceRegistry(Path(loaded["directories"]["issued"]) / "registry.json")
    assert next_invoice_number(2026, restored) == "2026-0002"


def test_invoice_directories_reject_blank_or_relative_paths(tmp_path):
    manager = ConfigManager(config_path=tmp_path / "config.json", data_dir=tmp_path / "old")
    config = manager.default()

    for path in ("", "relative"):
        with pytest.raises(ValueError):
            manager.set_invoice_directories(config, path, str(tmp_path / "issued"))


@pytest.mark.parametrize("custom_number", [False, True])
def test_switching_folder_updates_automatic_number_but_preserves_custom_number(tmp_path, custom_number):
    class Entry:
        def __init__(self, value):
            self.value = value

        def get(self):
            return self.value

        def delete(self, *_args):
            self.value = ""

        def insert(self, _index, value):
            self.value = value

    year = date.today().year
    old_dir, new_dir = tmp_path / "old", tmp_path / "new"
    old_registry = IssuedInvoiceRegistry(old_dir / "registry.json")
    new_registry = IssuedInvoiceRegistry(new_dir / "registry.json")
    new_registry.register("id", f"{year}-0003", date.today(), new_dir / "x.json", new_dir / "x.pdf")
    number = "CUSTOM" if custom_number else f"{year}-0001"
    symbol = "123" if custom_number else f"{year}0001"
    window = SimpleNamespace(
        config_manager=SimpleNamespace(load=lambda: {"directories": {"issued": str(new_dir), "drafts": str(tmp_path)}}),
        issued_dir=old_dir, registry=old_registry, invoice=SimpleNamespace(status="Rozpracovaná"),
        number_entry=Entry(number), vs_entry=Entry(symbol), refresh_supplier_settings=lambda: None,
    )

    CykloFakturyApp.refresh_settings(window)

    assert window.registry.path == new_registry.path
    assert window.number_entry.get() == ("CUSTOM" if custom_number else f"{year}-0004")
    assert window.vs_entry.get() == ("123" if custom_number else f"{year}0004")
