from __future__ import annotations

import os
import shutil
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from app.calculations import calculate_invoice
from app.invoice_numbering import IssuedInvoiceRegistry
from app.invoice_storage import save_invoice
from app.models import Invoice
from app.pdf_generator import generate_pdf
from app.validation import validate_invoice


def regenerate_issued_invoice(
    invoice: Invoice,
    registry_entry: dict,
    registry: IssuedInvoiceRegistry,
    asset_dir: Path,
    output_dir: Path,
    new_number: str | None = None,
) -> Invoice:
    if invoice.status != "Vystavená":
        raise ValueError("Upravit lze pouze již vystavenou fakturu.")
    if invoice.uuid != registry_entry.get("uuid") or invoice.number != registry_entry.get("number"):
        raise ValueError("Údaje faktury neodpovídají jejímu záznamu v registru.")

    original_uuid = invoice.uuid
    original_number = invoice.number
    overwrite = new_number is None
    if overwrite:
        json_path = Path(registry_entry["json_path"])
        pdf_path = Path(registry_entry["pdf_path"])
    else:
        if not new_number or registry.contains_number(new_number):
            raise ValueError(f"Číslo faktury {new_number!r} je již použité nebo neplatné.")
        json_path = output_dir / f"{new_number}.json"
        pdf_path = output_dir / f"{new_number}.pdf"
        if json_path.exists() or pdf_path.exists():
            raise FileExistsError("Cílový JSON nebo PDF již existuje; soubory nebyly přepsány.")

    issued = deepcopy(invoice)
    if new_number is not None:
        issued.uuid = str(uuid4())
        issued.number = new_number
        old_default_vs = "".join(character for character in original_number if character.isdigit())
        if issued.variable_symbol == old_default_vs:
            issued.variable_symbol = "".join(character for character in new_number if character.isdigit())
    issued.status = "Vystavená"
    issued.source_path = str(json_path)
    issued.totals = calculate_invoice(issued)

    errors = validate_invoice(issued, issuing=True)
    if errors:
        raise ValueError("\n".join(errors))
    if json_path.resolve() == pdf_path.resolve():
        raise ValueError("Cílové cesty JSON a PDF se nesmí shodovat.")

    json_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    token = str(uuid4())
    staged_json = json_path.with_name(f".{json_path.stem}.{token}.tmp.json")
    staged_pdf = pdf_path.with_name(f".{pdf_path.stem}.{token}.tmp.pdf")
    backups: dict[Path, Path] = {}
    committed: set[Path] = set()
    transaction_succeeded = False

    try:
        generate_pdf(issued, staged_pdf, asset_dir)
        save_invoice(issued, staged_json)

        if overwrite:
            for target in (json_path, pdf_path):
                if target.exists():
                    backup = target.with_name(f".{target.name}.{token}.bak")
                    shutil.copy2(target, backup)
                    backups[target] = backup

        os.replace(staged_pdf, pdf_path)
        committed.add(pdf_path)
        os.replace(staged_json, json_path)
        committed.add(json_path)

        if overwrite:
            registry.update(
                issued.uuid, issued.number, issued.issue_date, json_path, pdf_path
            )
        else:
            registry.register(
                issued.uuid, issued.number, issued.issue_date, json_path, pdf_path
            )
        transaction_succeeded = True
    except Exception as original_error:
        rollback_errors: list[str] = []
        for target in committed:
            backup = backups.get(target)
            try:
                if backup and backup.exists():
                    os.replace(backup, target)
                else:
                    target.unlink(missing_ok=True)
            except OSError as rollback_error:
                rollback_errors.append(f"{target}: {rollback_error}")
        if rollback_errors:
            raise RuntimeError(
                f"Uložení selhalo ({original_error}) a návrat původních souborů "
                f"se nezdařil: {'; '.join(rollback_errors)}. Záložní soubory byly ponechány."
            ) from original_error
        raise
    finally:
        staged_json.unlink(missing_ok=True)
        staged_pdf.unlink(missing_ok=True)
        if transaction_succeeded:
            for backup in backups.values():
                backup.unlink(missing_ok=True)

    return issued
