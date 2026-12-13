from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

from app.models import Supplier


def appdata_dir() -> Path:
    base = os.environ.get("APPDATA")
    return Path(base) / "CykloFaktury" if base else Path.home() / "AppData" / "Roaming" / "CykloFaktury"


def documents_dir() -> Path:
    base = os.environ.get("USERPROFILE")
    return Path(base) / "Documents" / "CykloFaktury" if base else Path.home() / "Documents" / "CykloFaktury"


class ConfigManager:
    def __init__(self, config_path: Path | None = None, data_dir: Path | None = None):
        self.config_path = config_path or appdata_dir() / "config.json"
        self.data_dir = data_dir or documents_dir()

    def default(self) -> dict[str, Any]:
        return {
            "format_version": "1.0",
            "supplier": {
                "name": "", "street": "", "postal_code": "", "city": "", "ico": "", "dic": "",
                "phone": "", "email": "", "bank_account": "", "bank_code": "",
                "iban": "", "vat_payer": False, "logo_path": "",
            },
            "numbering": {"year": None, "last_number": 0},
            "default_due_days": 14,
            "directories": {
                "drafts": str(self.data_dir / "Rozpracovane"),
                "issued": str(self.data_dir / "Vystavene"),
                "pdf": str(self.data_dir / "Vystavene"),
            },
            "vat_rates": [21, 12],
            "pdf": {"accent_color": "#3F8F68"},
        }

    def load(self) -> dict[str, Any]:
        if not self.config_path.exists():
            config = self.default()
            self.save(config)
            return config
        try:
            with self.config_path.open("r", encoding="utf-8") as file:
                config = json.load(file)
            if not isinstance(config, dict) or config.get("format_version") != "1.0":
                raise ValueError("Nepodporovaná nebo poškozená verze konfigurace.")
            return config
        except Exception as exc:
            raise RuntimeError(f"Konfigurace nelze načíst: {exc}") from exc

    def save(self, config: dict[str, Any]) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.config_path.with_suffix(".json.tmp")
        with temp.open("w", encoding="utf-8") as file:
            json.dump(config, file, ensure_ascii=False, indent=4)
            file.flush()
            os.fsync(file.fileno())
        temp.replace(self.config_path)

    def set_invoice_directories(
        self, config: dict[str, Any], drafts: str, issued: str
    ) -> None:
        paths = []
        for label, value in (("rozpracované", drafts), ("vystavené", issued)):
            if not value.strip():
                raise ValueError(f"Vyberte složku pro {label} faktury.")
            path = Path(value.strip()).expanduser()
            if not path.is_absolute():
                raise ValueError(f"Cesta pro {label} faktury musí být absolutní.")
            path.mkdir(parents=True, exist_ok=True)
            if not path.is_dir():
                raise ValueError(f"Cesta pro {label} faktury není složka.")
            paths.append(path)

        directories = config["directories"]
        directories.setdefault("registry", str(Path(directories["issued"]) / "registry.json"))
        directories["drafts"] = str(paths[0])
        directories["issued"] = str(paths[1])
        directories["pdf"] = str(paths[1])

    def store_logo(self, source_path: str | Path) -> Path:
        source = Path(source_path).expanduser()
        if not source.is_file():
            raise FileNotFoundError(f"Soubor s logem neexistuje: {source}")
        suffix = source.suffix.lower()
        if suffix not in {".png", ".jpg", ".jpeg"}:
            raise ValueError("Logo musí být ve formátu PNG nebo JPEG.")

        logo_dir = self.config_path.parent / "logos"
        destination = logo_dir / f"logo{suffix}"
        if source.resolve() == destination.resolve():
            return destination

        logo_dir.mkdir(parents=True, exist_ok=True)
        temporary = logo_dir / f".logo{suffix}.tmp"
        try:
            shutil.copy2(source, temporary)
            temporary.replace(destination)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise
        return destination

    def supplier(self) -> Supplier:
        data = self.load()["supplier"]
        return Supplier(**data)

    def preserve_corrupt_config(self) -> Path:
        if not self.config_path.exists():
            raise FileNotFoundError("Soubor konfigurace neexistuje.")
        target = self.config_path.with_suffix(".json.corrupt")
        shutil.copy2(self.config_path, target)
        return target
