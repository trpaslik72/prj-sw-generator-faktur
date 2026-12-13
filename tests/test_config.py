from PIL import Image as PillowImage
from datetime import date
from pathlib import Path
import pytest

from app.config import ConfigManager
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


def test_changing_directories_preserves_history_and_numbering(tmp_path):
    manager = ConfigManager(config_path=tmp_path / "config.json", data_dir=tmp_path / "old")
    config = manager.default()
    old_registry = IssuedInvoiceRegistry(tmp_path / "old" / "Vystavene" / "registry.json")
    old_registry.register("old-id", "2026-0001", date(2026, 1, 1), tmp_path / "old.json", tmp_path / "old.pdf")
    drafts, issued = tmp_path / "new" / "drafts", tmp_path / "new" / "issued"

    manager.set_invoice_directories(config, str(drafts), str(issued))
    manager.save(config)
    loaded = manager.load()
    registry = IssuedInvoiceRegistry(Path(loaded["directories"]["registry"]))

    assert Path(loaded["directories"]["drafts"]) == drafts
    assert Path(loaded["directories"]["issued"]) == issued
    assert registry.contains_number("2026-0001")
    assert next_invoice_number(2026, registry) == "2026-0002"
    assert drafts.is_dir() and issued.is_dir()
    manager.set_invoice_directories(loaded, str(drafts), str(tmp_path / "another-issued"))
    assert Path(loaded["directories"]["registry"]) == old_registry.path


def test_invoice_directories_reject_blank_or_relative_paths(tmp_path):
    manager = ConfigManager(config_path=tmp_path / "config.json", data_dir=tmp_path / "old")
    config = manager.default()

    for path in ("", "relative"):
        with pytest.raises(ValueError):
            manager.set_invoice_directories(config, path, str(tmp_path / "issued"))
