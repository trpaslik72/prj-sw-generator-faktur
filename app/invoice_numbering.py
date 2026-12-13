from __future__ import annotations

import json
import os
from datetime import date
from decimal import InvalidOperation
from pathlib import Path
from typing import Any

from app.invoice_storage import load_invoice


class IssuedInvoiceRegistry:
    def __init__(self, registry_path: Path):
        self.path = registry_path

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        with self.path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
            raise ValueError(f"Registr faktur nemá platný formát: {self.path}")
        return data

    def initialize(self) -> None:
        if self.path.exists():
            self.load()
            return
        rows: list[dict[str, Any]] = []
        numbers: set[str] = set()
        uuids: set[str] = set()
        for path in sorted(self.path.parent.glob("*.json")):
            if path == self.path:
                continue
            try:
                invoice = load_invoice(path)
            except (OSError, ValueError, TypeError, KeyError, InvalidOperation) as exc:
                raise ValueError(f"Nelze obnovit registr ze souboru {path}: {exc}") from exc
            if invoice.status != "Vystavená" or not invoice.number or not invoice.uuid:
                raise ValueError(f"Soubor {path} není platná vystavená faktura.")
            if invoice.number in numbers or invoice.uuid in uuids:
                raise ValueError(f"Duplicitní číslo nebo UUID ve faktuře {path}.")
            numbers.add(invoice.number)
            uuids.add(invoice.uuid)
            rows.append({
                "uuid": invoice.uuid,
                "number": invoice.number,
                "issue_date": invoice.issue_date.isoformat(),
                "json_path": str(path.resolve()),
                "pdf_path": str(path.with_suffix(".pdf").resolve()),
            })
        self.save(rows)

    def save(self, rows: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".json.tmp")
        with temp.open("w", encoding="utf-8") as file:
            json.dump(rows, file, ensure_ascii=False, indent=4)
            file.flush()
            os.fsync(file.fileno())
        temp.replace(self.path)

    def contains_number(self, number: str) -> bool:
        return any(row.get("number") == number for row in self.load())

    def register(self, invoice_uuid: str, number: str, issue_date: date,
                 json_path: Path, pdf_path: Path) -> None:
        rows = self.load()
        rows.append({
            "uuid": invoice_uuid,
            "number": number,
            "issue_date": issue_date.isoformat(),
            "json_path": str(json_path),
            "pdf_path": str(pdf_path),
        })
        self.save(rows)

    def update(self, invoice_uuid: str, number: str, issue_date: date,
               json_path: Path, pdf_path: Path) -> None:
        rows = self.load()
        for row in rows:
            if row.get("uuid") == invoice_uuid:
                row.update({
                    "number": number,
                    "issue_date": issue_date.isoformat(),
                    "json_path": str(json_path),
                    "pdf_path": str(pdf_path),
                })
                self.save(rows)
                return
        raise ValueError(f"V registru nebyla nalezena faktura UUID {invoice_uuid}.")


def next_invoice_number(year: int, registry: IssuedInvoiceRegistry) -> str:
    highest = 0
    for row in registry.load():
        number = str(row.get("number", ""))
        if number.startswith(f"{year}-"):
            try:
                highest = max(highest, int(number.split("-", 1)[1]))
            except (ValueError, IndexError):
                pass
    return f"{year}-{highest + 1:04d}"
