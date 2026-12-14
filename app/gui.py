from __future__ import annotations

import os
import subprocess
import sys
from copy import deepcopy
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable

import customtkinter as ctk
from PIL import Image as PillowImage

from app.calculations import calculate_invoice
from app.config import ConfigManager
from app.formatting import decimal_from_text, format_money
from app.invoice_numbering import IssuedInvoiceRegistry, next_invoice_number
from app.invoice_storage import load_invoice, save_invoice
from app.issued_invoice_update import regenerate_issued_invoice
from app.models import Customer, Invoice, InvoiceItem, Supplier
from app.pdf_generator import generate_pdf
from app.validation import validate_invoice
from app.version import APP_DESCRIPTION, APP_NAME, APP_PUBLISHER, APP_VERSION


class SettingsWindow(ctk.CTkToplevel):
    def __init__(
        self,
        master,
        config_manager: ConfigManager,
        on_saved: Callable[[], None] | None = None,
    ):
        super().__init__(master)
        self.title("Nastavení")
        self.geometry("760x700")
        self.transient(master)
        self.lift()
        self.focus_force()
        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))
        self.bind("<Escape>", lambda _event: self.destroy())
        self.grab_set()
        self.config_manager = config_manager
        self.on_saved = on_saved
        self.config = config_manager.load()
        supplier = self.config["supplier"]
        self.entries: dict[str, ctk.CTkEntry] = {}
        frame = ctk.CTkScrollableFrame(self)
        frame.pack(fill="both", expand=True, padx=10, pady=10)
        fields = [
            ("name", "Název firmy nebo jméno"),
            ("street", "Ulice a číslo popisné"),
            ("postal_code", "PSČ"), ("city", "Město"),
            ("ico", "IČO"), ("dic", "DIČ"),
            ("phone", "Telefon"), ("email", "E-mail"),
            ("bank_account", "Bankovní účet"), ("bank_code", "Kód banky"),
            ("iban", "IBAN (nepovinné)"),
        ]
        for key, label in fields:
            ctk.CTkLabel(frame, text=label).pack(anchor="w", pady=(6, 0))
            entry = ctk.CTkEntry(frame)
            entry.insert(0, str(supplier.get(key, "")))
            entry.pack(fill="x")
            self.entries[key] = entry
        ctk.CTkLabel(frame, text="Logo firmy (nepovinné)").pack(anchor="w", pady=(6, 0))
        logo_row = ctk.CTkFrame(frame, fg_color="transparent")
        logo_row.pack(fill="x")
        self.logo_entry = ctk.CTkEntry(logo_row)
        self.logo_entry.insert(0, str(supplier.get("logo_path", "")))
        self.logo_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ctk.CTkButton(logo_row, text="Vybrat…", width=90, command=self.choose_logo).pack(side="left", padx=2)
        ctk.CTkButton(logo_row, text="Odebrat", width=80, command=self.clear_logo).pack(side="left", padx=2)
        self.vat = ctk.CTkCheckBox(frame, text="Plátce DPH")
        if supplier.get("vat_payer"):
            self.vat.select()
        self.vat.pack(anchor="w", pady=10)
        ctk.CTkLabel(frame, text="Výchozí splatnost (dny)").pack(anchor="w")
        self.due_days = ctk.CTkEntry(frame)
        self.due_days.insert(0, str(self.config.get("default_due_days", 14)))
        self.due_days.pack(fill="x")
        self.directory_entries: dict[str, ctk.CTkEntry] = {}
        for key, label in (
            ("drafts", "Složka rozpracovaných faktur"),
            ("issued", "Složka vystavených faktur (JSON a PDF)"),
        ):
            ctk.CTkLabel(frame, text=label).pack(anchor="w", pady=(8, 0))
            directory_row = ctk.CTkFrame(frame, fg_color="transparent")
            directory_row.pack(fill="x")
            entry = ctk.CTkEntry(directory_row)
            entry.insert(0, self.config["directories"][key])
            entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
            self.directory_entries[key] = entry
            ctk.CTkButton(
                directory_row, text="Vybrat…", width=90,
                command=lambda selected_entry=entry: self.choose_directory(selected_entry),
            ).pack(side="left")
        ctk.CTkLabel(
            frame,
            text="Každá složka vystavených faktur má vlastní registr a historii.",
            anchor="w",
            wraplength=650,
        ).pack(fill="x", pady=(6, 0))
        ctk.CTkButton(frame, text="Uložit nastavení", command=self.save).pack(pady=15)

    def choose_directory(self, entry: ctk.CTkEntry):
        current = Path(entry.get())
        options = {"parent": self, "title": "Vyberte složku pro faktury"}
        if current.is_dir():
            options["initialdir"] = str(current)
        path = filedialog.askdirectory(**options)
        if path:
            entry.delete(0, "end")
            entry.insert(0, path)

    def choose_logo(self):
        path = filedialog.askopenfilename(
            parent=self,
            title="Vyberte logo firmy",
            filetypes=[("Obrázky", "*.png *.jpg *.jpeg"), ("Všechny soubory", "*.*")],
        )
        if not path:
            return
        try:
            with PillowImage.open(path) as image:
                if image.format not in {"PNG", "JPEG"}:
                    raise ValueError("Vyberte obrázek ve formátu PNG nebo JPEG.")
                image.verify()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Neplatné logo", f"Obrázek nelze použít jako logo:\n{exc}", parent=self)
            return
        self.logo_entry.delete(0, "end")
        self.logo_entry.insert(0, path)

    def clear_logo(self):
        self.logo_entry.delete(0, "end")

    def save(self):
        try:
            due = int(self.due_days.get())
            if due < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Chyba", "Výchozí splatnost musí být nezáporné celé číslo.")
            return
        supplier = {key: entry.get().strip() for key, entry in self.entries.items()}
        logo_path = self.logo_entry.get().strip()
        if logo_path:
            try:
                with PillowImage.open(logo_path) as image:
                    if image.format not in {"PNG", "JPEG"}:
                        raise ValueError("Logo musí být ve formátu PNG nebo JPEG.")
                    image.verify()
                supplier["logo_path"] = str(self.config_manager.store_logo(logo_path))
            except (OSError, ValueError) as exc:
                messagebox.showerror(
                    "Logo nelze uložit",
                    f"Vybraný soubor s logem již není dostupný nebo není platný obrázek.\n"
                    f"Vyberte ho znovu a uložte nastavení.\n\n{exc}",
                    parent=self,
                )
                return
        else:
            supplier["logo_path"] = ""
        supplier["vat_payer"] = bool(self.vat.get())
        self.config["supplier"] = supplier
        self.config["default_due_days"] = due
        try:
            requested_issued = Path(self.directory_entries["issued"].get().strip()).expanduser()
            if (self.master.editing_issued_entry is not None
                    and requested_issued.resolve() != self.master.issued_dir.resolve()):
                raise ValueError("Před změnou složky dokončete úpravu vystavené faktury.")
            self.config_manager.set_invoice_directories(
                self.config,
                self.directory_entries["drafts"].get(),
                self.directory_entries["issued"].get(),
            )
            IssuedInvoiceRegistry(Path(self.config["directories"]["issued"]) / "registry.json").initialize()
            self.config_manager.save(self.config)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Nastavení nelze uložit", str(exc), parent=self)
            return
        if self.on_saved:
            self.on_saved()
        messagebox.showinfo("Uloženo", "Nastavení bylo uloženo.")
        self.destroy()


class HistoryWindow(ctk.CTkToplevel):
    def __init__(self, master, registry: IssuedInvoiceRegistry, on_copy, on_edit):
        super().__init__(master)
        self.title("Vystavené faktury")
        self.geometry("900x500")
        self.transient(master)
        self.lift()
        self.focus_force()
        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))
        self.bind("<Escape>", lambda _event: self.destroy())
        self.grab_set()
        self.registry = registry
        self.config_manager = master.config_manager
        self.on_copy = on_copy
        self.on_edit = on_edit
        search = ctk.CTkFrame(self)
        search.pack(fill="x", padx=10, pady=10)
        self.search_entry = ctk.CTkEntry(search)
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind("<Return>", lambda _event: self.refresh())
        ctk.CTkButton(search, text="Hledat", command=self.refresh).pack(side="left", padx=5)
        ctk.CTkButton(search, text="Znovu načíst", command=self.refresh).pack(side="left")
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "History.Treeview", background="#1e1e1e", fieldbackground="#1e1e1e",
            foreground="#e0e0e0", rowheight=30, borderwidth=0, font=("Segoe UI", 10),
        )
        style.map(
            "History.Treeview",
            background=[("selected", "#094771")],
            foreground=[("selected", "#ffffff")],
        )
        style.configure(
            "History.Treeview.Heading", background="#333333", foreground="#e0e0e0",
            relief="flat", font=("Segoe UI", 10, "bold"),
        )
        style.map("History.Treeview.Heading", background=[("active", "#424242")])

        table_frame = ctk.CTkFrame(self)
        table_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
        self.table = ttk.Treeview(
            table_frame, columns=("number", "date", "customer", "total", "pdf"),
            show="headings", selectmode="browse", style="History.Treeview",
        )
        for column, heading, width, anchor in (
            ("number", "Číslo faktury", 115, "w"),
            ("date", "Datum vystavení", 125, "w"),
            ("customer", "Odběratel", 180, "w"),
            ("total", "Částka", 120, "e"),
            ("pdf", "Cesta k PDF", 400, "w"),
        ):
            self.table.heading(column, text=heading, anchor=anchor)
            self.table.column(column, width=width, minwidth=80, anchor=anchor, stretch=column in ("customer", "pdf"))
        vertical_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        horizontal_scroll = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=vertical_scroll.set, xscrollcommand=horizontal_scroll.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        vertical_scroll.grid(row=0, column=1, sticky="ns")
        horizontal_scroll.grid(row=1, column=0, sticky="ew")
        self.rows: list[dict] = []
        ctk.CTkButton(self, text="Otevřít PDF", command=self.open_pdf).pack(side="left", padx=10, pady=10)
        ctk.CTkButton(self, text="Otevřít umístění PDF", command=self.open_pdf_location).pack(side="left", padx=(0, 10), pady=10)
        ctk.CTkButton(self, text="Otevřít JSON pro čtení", command=self.open_json).pack(side="left", pady=10)
        ctk.CTkButton(self, text="Upravit fakturu", command=self.edit_invoice).pack(side="left", padx=10, pady=10)
        ctk.CTkButton(self, text="Vytvořit kopii", command=self.copy_invoice).pack(side="right", padx=10, pady=10)
        self.refresh()

    def refresh(self):
        query = self.search_entry.get().strip()
        self.rows = [row for row in self.registry.load() if not query or query in str(row.get("number", ""))]
        self.table.delete(*self.table.get_children())
        for index, row in enumerate(self.rows):
            json_path = Path(row.get("json_path", ""))
            customer = ""
            total = ""
            if json_path.exists():
                try:
                    invoice = load_invoice(json_path)
                    customer = invoice.customer.name
                    total = format_money(invoice.totals.gross_total)
                except Exception:
                    pass
            self.table.insert(
                "", "end", iid=str(index),
                values=(row.get("number", ""), row.get("issue_date", ""), customer, total, row.get("pdf_path", "")),
            )

    def selected_row(self):
        selected = self.table.selection()
        if not selected:
            messagebox.showwarning("Nevybraná faktura", "Nejprve vyberte fakturu v seznamu.", parent=self)
            return None
        return self.rows[int(selected[0])]

    def open_pdf(self):
        row = self.selected_row()
        if not row:
            return
        path = Path(row.get("pdf_path", ""))
        if not path.exists():
            messagebox.showwarning("Nenalezeno", "Soubor PDF neexistuje.")
            return
        os.startfile(str(path))

    def open_pdf_location(self):
        row = self.selected_row()
        if not row:
            return
        pdf_path = row.get("pdf_path")
        if not pdf_path or not Path(pdf_path).is_file():
            messagebox.showwarning("Nenalezeno", "Soubor PDF neexistuje.", parent=self)
            return
        try:
            subprocess.Popen(["explorer.exe", "/select,", str(Path(pdf_path).resolve())])
        except OSError as exc:
            messagebox.showerror("Umístění nelze otevřít", str(exc), parent=self)

    def open_json(self):
        row = self.selected_row()
        if not row:
            return
        path = Path(row.get("json_path", ""))
        if not path.exists():
            messagebox.showwarning("Nenalezeno", "Soubor JSON neexistuje.")
            return
        try:
            os.startfile(str(path))
        except Exception as exc:
            messagebox.showerror("Chyba", f"JSON nelze otevřít: {exc}")

    def edit_invoice(self):
        row = self.selected_row()
        if not row:
            return
        path = Path(row.get("json_path", ""))
        if not path.is_file():
            messagebox.showwarning("Nenalezeno", "Soubor JSON neexistuje.")
            return
        try:
            invoice = load_invoice(path)
            if invoice.status != "Vystavená":
                messagebox.showwarning("Nelze upravit", "Vybraný doklad není vystavená faktura.")
                return
            if self.on_edit(invoice, row):
                self.destroy()
        except Exception as exc:
            messagebox.showerror("Nelze otevřít fakturu k úpravě", str(exc))

    def copy_invoice(self):
        row = self.selected_row()
        if not row:
            return
        path = Path(row.get("json_path", ""))
        if not path.exists():
            messagebox.showwarning("Nenalezeno", "Soubor JSON neexistuje.")
            return
        invoice = load_invoice(path)
        invoice.uuid = __import__("uuid").uuid4().__str__()
        invoice.status = "Rozpracovaná"
        invoice.number = ""
        invoice.variable_symbol = ""
        invoice.issue_date = date.today()
        invoice.due_date = date.today() + timedelta(days=int(self.config_manager.load().get("default_due_days", 14)))
        invoice.source_path = ""
        self.on_copy(invoice)


class IssuedEditChoiceWindow(ctk.CTkToplevel):
    def __init__(self, master, invoice_number: str):
        super().__init__(master)
        self.title("Přegenerovat fakturu")
        self.geometry("560x300")
        self.resizable(False, False)
        self.transient(master)
        self.result: tuple[str, bool] | None = None
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        frame = ctk.CTkFrame(self)
        frame.pack(fill="both", expand=True, padx=14, pady=14)
        ctk.CTkLabel(
            frame,
            text=f"Jak chcete uložit změny faktury {invoice_number}?",
            font=ctk.CTkFont(weight="bold"),
        ).pack(anchor="w", padx=10, pady=(10, 4))
        ctk.CTkLabel(
            frame,
            text="Přepsání nahradí původní PDF i JSON. Nové číslo ponechá původní fakturu v historii.",
            wraplength=500,
            justify="left",
        ).pack(anchor="w", padx=10, pady=4)
        self.update_supplier = ctk.CTkCheckBox(
            frame, text="Převzít aktuální údaje dodavatele z nastavení",
        )
        self.update_supplier.pack(anchor="w", padx=10, pady=(10, 0))
        ctk.CTkLabel(
            frame,
            text="Nahradí všechny údaje dodavatele včetně účtu, loga a plátcovství DPH.",
            wraplength=500,
            justify="left",
        ).pack(anchor="w", padx=10, pady=(2, 0))
        buttons = ctk.CTkFrame(frame, fg_color="transparent")
        buttons.pack(fill="x", side="bottom", padx=4, pady=10)
        ctk.CTkButton(
            buttons, text="Přepsat původní", command=lambda: self.choose("overwrite")
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            buttons, text="Nové číslo", command=lambda: self.choose("new")
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            buttons, text="Zrušit", fg_color="#3c3c3c", hover_color="#505050",
            command=self.destroy,
        ).pack(side="right", padx=4)
        self.grab_set()
        self.lift()
        self.focus_force()
        self.wait_window()

    def choose(self, result: str):
        self.result = (result, bool(self.update_supplier.get()))
        self.destroy()


class AboutWindow(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("O aplikaci")
        self.geometry("420x260")
        self.resizable(False, False)
        self.transient(master)
        self.lift()
        self.focus_force()
        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))
        self.bind("<Escape>", lambda _event: self.destroy())

        frame = ctk.CTkFrame(self)
        frame.pack(fill="both", expand=True, padx=16, pady=16)
        ctk.CTkLabel(
            frame,
            text=APP_NAME,
            font=ctk.CTkFont(size=22, weight="bold"),
        ).pack(pady=(18, 8))
        ctk.CTkLabel(frame, text=f"Verze {APP_VERSION}").pack(pady=4)
        ctk.CTkLabel(frame, text=f"Vydavatel: {APP_PUBLISHER}").pack(pady=4)
        ctk.CTkLabel(
            frame,
            text=APP_DESCRIPTION,
            wraplength=360,
        ).pack(pady=8)
        ctk.CTkButton(frame, text="Zavřít", command=self.destroy).pack(pady=(8, 12))


class CykloFakturyApp(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        super().__init__()
        self.title("CykloFaktury")
        self.geometry("1180x760")
        self.minsize(900, 650)
        self.config_manager = ConfigManager()
        try:
            self.config = self.config_manager.load()
        except RuntimeError as exc:
            preserved = self.config_manager.preserve_corrupt_config()
            restore = messagebox.askyesnocancel(
                "Poškozená konfigurace",
                f"{exc}\nPoškozený soubor byl zachován jako:\n{preserved}\n"
                "Obnovit výchozí konfiguraci?"
            )
            if restore:
                self.config = self.config_manager.default()
                self.config_manager.save(self.config)
            else:
                raise
        self.drafts_dir = Path(self.config["directories"]["drafts"])
        self.issued_dir = Path(self.config["directories"]["issued"])
        self.registry = IssuedInvoiceRegistry(self.issued_dir / "registry.json")
        try:
            self.registry.initialize()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Registr faktur nelze načíst", str(exc), parent=self)
            self.destroy()
            raise
        self.asset_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
        self.invoice = Invoice.new_draft(self.config_manager.supplier(),
                                         int(self.config.get("default_due_days", 14)))
        self.invoice.number = next_invoice_number(date.today().year, self.registry)
        self.invoice.variable_symbol = self.invoice.number.replace("-", "").replace("/", "")
        self.dirty = False
        self.editing_issued_entry: dict | None = None
        self.build_ui()
        self.protocol("WM_DELETE_WINDOW", self.close_app)
        self.bind("<Control-n>", lambda _: self.new_invoice())
        self.bind("<Control-o>", lambda _: self.open_invoice())
        self.bind("<Control-s>", lambda _: self.save_draft())

    def build_ui(self):
        top = ctk.CTkFrame(self)
        top.pack(fill="x", padx=10, pady=10)
        for text, command in [
            ("Nová faktura", self.new_invoice), ("Otevřít fakturu", self.open_invoice),
            ("Uložit fakturu", self.save_draft), ("Uložit jako", self.save_draft_as),
            ("Vystavit fakturu", self.issue_invoice), ("Nastavení", self.open_settings),
            ("Vystavené faktury", self.open_history), ("O aplikaci", self.open_about),
        ]:
            colors = (
                {"fg_color": "#007acc", "hover_color": "#0062a3"}
                if text == "Vystavit fakturu"
                else {"fg_color": "#3c3c3c", "hover_color": "#505050"}
            )
            width = 110 if text == "O aplikaci" else 140
            if text == "Vystavit fakturu":
                self.issue_button = ctk.CTkButton(top, text=text, command=command, width=width, **colors)
                button = self.issue_button
            else:
                button = ctk.CTkButton(top, text=text, command=command, width=width, **colors)
            button.pack(side="left", padx=3)

        self.issued_edit_banner = ctk.CTkLabel(
            self,
            text="",
            height=1,
            text_color="#ffcc66",
            anchor="w",
        )
        self.issued_edit_banner.pack(fill="x", padx=14)
        self.body = ctk.CTkScrollableFrame(self)
        self.body.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        body = self.body

        ctk.CTkLabel(body, text="Údaje faktury", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        invoice_frame = ctk.CTkFrame(body)
        invoice_frame.pack(fill="x", pady=5)
        self.number_entry = self.field(invoice_frame, "Číslo faktury", 0, 0)
        self.issue_entry = self.field(invoice_frame, "Datum vystavení", 0, 1)
        self.service_entry = self.field(invoice_frame, "Datum plnění", 1, 0)
        self.due_entry = self.field(invoice_frame, "Datum splatnosti", 1, 1)
        self.payment_var = ctk.StringVar(value=self.invoice.payment_method)
        ctk.CTkLabel(invoice_frame, text="Způsob úhrady").grid(row=2, column=0, sticky="w", padx=5)
        ctk.CTkOptionMenu(invoice_frame, variable=self.payment_var,
                          values=["Bankovní převod", "Hotově", "Platební karta"]).grid(row=2, column=1, sticky="ew", padx=5)
        self.vs_entry = self.field(invoice_frame, "Variabilní symbol", 3, 0)
        self.note_entry = self.field(invoice_frame, "Poznámka", 3, 1)

        ctk.CTkLabel(body, text="Dodavatel", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 0))
        supplier_frame = ctk.CTkFrame(body)
        supplier_frame.pack(fill="x", pady=5)
        self.supplier_label = ctk.CTkLabel(supplier_frame, text="")
        self.supplier_label.pack(anchor="w", padx=10, pady=10)

        ctk.CTkLabel(body, text="Odběratel", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 0))
        customer_frame = ctk.CTkFrame(body)
        customer_frame.pack(fill="x", pady=5)
        self.customer_entries = {}
        labels = [("name", "Název"), ("street", "Ulice"), ("postal_code", "PSČ"),
                  ("city", "Město"), ("ico", "IČO"), ("dic", "DIČ")]
        for index, (key, label) in enumerate(labels):
            self.customer_entries[key] = self.field(customer_frame, label, index // 3, index % 3)

        ctk.CTkLabel(body, text="Položky", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 0))
        self.items_frame = ctk.CTkFrame(body)
        self.items_frame.pack(fill="x", pady=5)
        ctk.CTkButton(body, text="Přidat položku", command=self.add_item).pack(anchor="w", pady=5)

        ctk.CTkLabel(body, text="Souhrn", font=ctk.CTkFont(weight="bold")).pack(anchor="w", pady=(10, 0))
        self.summary_label = ctk.CTkLabel(body, text="", font=ctk.CTkFont(size=15, weight="bold"))
        self.summary_label.pack(anchor="w", padx=5)
        self.refresh_all()

    def field(self, parent, label, row, column):
        ctk.CTkLabel(parent, text=label).grid(row=row, column=column*2, sticky="w", padx=5, pady=3)
        entry = ctk.CTkEntry(parent, width=220)
        entry.grid(row=row, column=column*2+1, sticky="ew", padx=5, pady=3)
        parent.grid_columnconfigure(column*2+1, weight=1)
        entry.bind("<KeyRelease>", lambda _: self.mark_dirty())
        return entry

    def refresh_all(self):
        editing_issued = self.editing_issued_entry is not None
        self.issue_button.configure(
            text="Přegenerovat fakturu" if editing_issued else "Vystavit fakturu"
        )
        self.number_entry.configure(state="normal")
        self.number_entry.delete(0, "end")
        self.number_entry.insert(0, self.invoice.number)
        if editing_issued:
            self.number_entry.configure(state="disabled")
            self.issued_edit_banner.configure(
                height=28,
                text=f"Upravujete vystavenou fakturu {self.invoice.number}. Změny potvrďte tlačítkem Přegenerovat fakturu."
            )
            self.issued_edit_banner.pack_configure(pady=(0, 6))
        else:
            self.issued_edit_banner.configure(height=1, text="")
            self.issued_edit_banner.pack_configure(pady=0)
        self.issue_entry.delete(0, "end")
        self.issue_entry.insert(0, self.invoice.issue_date.strftime("%d.%m.%Y"))
        self.service_entry.delete(0, "end")
        if self.invoice.service_date:
            self.service_entry.insert(0, self.invoice.service_date.strftime("%d.%m.%Y"))
        self.due_entry.delete(0, "end")
        if self.invoice.due_date:
            self.due_entry.insert(0, self.invoice.due_date.strftime("%d.%m.%Y"))
        self.vs_entry.delete(0, "end")
        self.vs_entry.insert(0, self.invoice.variable_symbol)
        self.note_entry.delete(0, "end")
        self.note_entry.insert(0, self.invoice.note)
        self.payment_var.set(self.invoice.payment_method)
        for key, entry in self.customer_entries.items():
            entry.delete(0, "end")
            entry.insert(0, getattr(self.invoice.customer, key))
        supplier = self.invoice.supplier
        self.supplier_label.configure(text=f"{supplier.name or '(neudáno)'}\n{supplier.street} {supplier.city}\nIČO: {supplier.ico}")
        self.render_items()
        self.update_summary()

    def render_items(self):
        for widget in self.items_frame.winfo_children():
            widget.destroy()
        for index, item in enumerate(self.invoice.items):
            row = ctk.CTkFrame(self.items_frame)
            row.pack(fill="x", pady=2)
            name_entry = ctk.CTkTextbox(row, height=56, wrap="word")
            name_entry.insert("1.0", item.name)
            name_entry.pack(fill="x", expand=True, padx=4, pady=(4, 2))
            name_entry.bind(
                "<KeyRelease>",
                lambda _event, i=index, entry=name_entry: self.update_item(i, "name", entry),
            )

            details = ctk.CTkFrame(row, fg_color="transparent")
            details.pack(fill="x", padx=2, pady=(0, 4))
            fields = [
                ("quantity", str(item.quantity).replace(".", ","), "Množství"),
                ("unit", item.unit, "Jednotka"),
                ("unit_price", str(item.unit_price).replace(".", ","), "Cena"),
                ("vat_rate", str(item.vat_rate).replace(".", ","), "DPH %"),
            ]
            for key, value, label in fields:
                entry = ctk.CTkEntry(details, width=130, placeholder_text=label)
                entry.insert(0, value)
                entry.pack(side="left", padx=2)
                entry.bind("<KeyRelease>", lambda _e, i=index, k=key, e=entry: self.update_item(i, k, e))
            ctk.CTkButton(details, text="×", width=35, command=lambda i=index: self.remove_item(i)).pack(side="left", padx=2)

    def add_item(self):
        self.invoice.items.append(InvoiceItem())
        self.render_items()
        self.update_summary()
        self.mark_dirty()

    def remove_item(self, index):
        if 0 <= index < len(self.invoice.items):
            del self.invoice.items[index]
            self.render_items()
            self.update_summary()
            self.mark_dirty()

    def update_item(self, index, key, entry):
        try:
            value = entry.get("1.0", "end-1c") if key == "name" else entry.get()
            item = self.invoice.items[index]
            if key in ("quantity", "unit_price", "vat_rate"):
                setattr(item, key, decimal_from_text(value))
            else:
                setattr(item, key, value)
            self.update_summary()
            self.mark_dirty()
        except (InvalidOperation, ValueError):
            pass

    def update_summary(self):
        self.invoice.totals = calculate_invoice(self.invoice)
        text = f"Položky: {format_money(self.invoice.totals.net_total)}\n"
        if self.invoice.supplier.vat_payer:
            text += f"DPH: {format_money(self.invoice.totals.vat_total)}\n"
        text += f"K úhradě: {format_money(self.invoice.totals.gross_total)}"
        self.summary_label.configure(text=text)

    def read_form(self):
        self.invoice.number = self.number_entry.get().strip()
        self.invoice.issue_date = date.today()
        try:
            self.invoice.issue_date = datetime.strptime(self.issue_entry.get().strip(), "%d.%m.%Y").date()
        except ValueError:
            pass
        try:
            self.invoice.service_date = datetime.strptime(self.service_entry.get().strip(), "%d.%m.%Y").date() if self.service_entry.get().strip() else None
        except ValueError:
            self.invoice.service_date = None
        try:
            self.invoice.due_date = datetime.strptime(self.due_entry.get().strip(), "%d.%m.%Y").date() if self.due_entry.get().strip() else None
        except ValueError:
            self.invoice.due_date = None
        self.invoice.payment_method = self.payment_var.get()
        self.invoice.variable_symbol = "".join(ch for ch in self.vs_entry.get().strip() if ch.isdigit())
        self.invoice.note = self.note_entry.get().strip()
        for key, entry in self.customer_entries.items():
            setattr(self.invoice.customer, key, entry.get().strip())
        self.invoice.totals = calculate_invoice(self.invoice)

    def mark_dirty(self):
        self.dirty = True

    def confirm_unsaved(self) -> bool:
        if not self.dirty:
            return True
        result = messagebox.askyesnocancel(
            "Neuložené změny",
            "Faktura obsahuje neuložené změny.\nChcete ji před ukončením uložit?",
        )
        if result is True:
            if self.editing_issued_entry is not None:
                return self.regenerate_issued_invoice()
            return self.save_draft()
        return result is False

    def new_invoice(self):
        if not self.confirm_unsaved():
            return
        self.editing_issued_entry = None
        due = int(self.config.get("default_due_days", 14))
        supplier = self.config_manager.supplier()
        self.invoice = Invoice.new_draft(supplier, due)
        self.invoice.number = next_invoice_number(date.today().year, self.registry)
        self.invoice.variable_symbol = self.invoice.number.replace("-", "")
        self.dirty = False
        self.refresh_all()

    def open_invoice(self):
        if not self.confirm_unsaved():
            return
        path = filedialog.askopenfilename(defaultextension=".json",
                                          filetypes=[("JSON faktury", "*.json")])
        if not path:
            return
        try:
            self.invoice = load_invoice(Path(path))
            self.editing_issued_entry = None
            self.dirty = False
            self.refresh_all()
        except Exception as exc:
            messagebox.showerror("Nelze načíst fakturu", str(exc))

    def save_draft(self) -> bool:
        if self.editing_issued_entry is not None:
            return self.regenerate_issued_invoice()
        self.read_form()
        if self.invoice.status == "Vystavená":
            messagebox.showwarning("Neměnná faktura", "Vystavenou fakturu nelze upravovat.")
            return False
        return self.save_draft_as_path(self.invoice.source_path or "")

    def save_draft_as(self) -> bool:
        if self.editing_issued_entry is not None:
            messagebox.showwarning(
                "Vystavená faktura",
                "Upravenou vystavenou fakturu uložte tlačítkem Přegenerovat fakturu.",
            )
            return False
        self.read_form()
        return self.save_draft_as_path("")

    def save_draft_as_path(self, existing_path: str) -> bool:
        if existing_path:
            path = Path(existing_path)
        else:
            path = Path(filedialog.asksaveasfilename(
                defaultextension=".json",
                initialdir=str(self.drafts_dir),
                initialfile=f"faktura-{self.invoice.uuid}.json",
                filetypes=[("JSON faktury", "*.json")],
            ))
            if not str(path) or str(path) == ".":
                return False
        try:
            self.invoice.source_path = str(path)
            save_invoice(self.invoice, path)
            self.dirty = False
            messagebox.showinfo("Uloženo", f"Rozpracovaná faktura byla uložena:\n{path}")
            return True
        except Exception as exc:
            messagebox.showerror("Chyba ukládání", str(exc))
            return False

    def issue_invoice(self):
        if self.editing_issued_entry is not None:
            return self.regenerate_issued_invoice()
        self.read_form()
        if self.invoice.status == "Vystavená":
            messagebox.showwarning("Neměnná faktura", "Faktura je již vystavená.")
            return
        if not self.invoice.number:
            self.invoice.number = next_invoice_number(date.today().year, self.registry)
        if not self.invoice.variable_symbol:
            self.invoice.variable_symbol = "".join(ch for ch in self.invoice.number if ch.isdigit())
        errors = validate_invoice(self.invoice, issuing=True)
        if errors:
            messagebox.showerror("Faktura nelze vystavit", "\n".join(errors))
            return
        if self.registry.contains_number(self.invoice.number):
            messagebox.showerror("Duplicitní číslo", f"Číslo {self.invoice.number} již bylo použito.")
            return
        json_path = self.issued_dir / f"{self.invoice.number}.json"
        pdf_path = self.issued_dir / f"{self.invoice.number}.pdf"
        if json_path.exists() or pdf_path.exists():
            messagebox.showerror("Cílový soubor existuje", "Výstupní JSON nebo PDF již existuje. Číslo nebylo vystaveno.")
            return
        try:
            temp_json = json_path.with_suffix(".json.tmp")
            temp_pdf = pdf_path.with_suffix(".pdf.tmp")
            issued = Invoice(
                uuid=self.invoice.uuid, format_version=self.invoice.format_version,
                number=self.invoice.number, status="Vystavená",
                issue_date=self.invoice.issue_date, service_date=self.invoice.service_date,
                due_date=self.invoice.due_date, payment_method=self.invoice.payment_method,
                variable_symbol=self.invoice.variable_symbol, note=self.invoice.note,
                supplier=self.invoice.supplier, customer=self.invoice.customer,
                items=self.invoice.items, vat_rates=self.invoice.vat_rates,
            )
            issued.totals = calculate_invoice(issued)
            generate_pdf(issued, temp_pdf, self.asset_dir)
            save_invoice(issued, temp_json)
            temp_pdf.replace(pdf_path)
            temp_json.replace(json_path)
            issued.source_path = str(json_path)
            self.registry.register(issued.uuid, issued.number, issued.issue_date, json_path, pdf_path)
            self.invoice = issued
            self.dirty = False
            self.refresh_all()
            result = messagebox.askyesnocancel(
                "Faktura vystavená",
                "Faktura byla vystavená a PDF bylo vytvořeno.\nChcete otevřít PDF?",
            )
            if result:
                os.startfile(str(pdf_path))
        except Exception as exc:
            temp_json = json_path.with_suffix(".json.tmp")
            temp_pdf = pdf_path.with_suffix(".pdf.tmp")
            temp_json.unlink(missing_ok=True)
            temp_pdf.unlink(missing_ok=True)
            messagebox.showerror("Vystavení se nezdařilo", f"{exc}\nČíslo nebylo definitivně přiděleno.")
            return False
        return True

    def regenerate_issued_invoice(self) -> bool:
        registry_entry = self.editing_issued_entry
        if registry_entry is None:
            return False
        self.read_form()
        result = IssuedEditChoiceWindow(self, self.invoice.number).result
        if result is None:
            return False
        choice, update_supplier = result

        new_number = None
        if choice == "new":
            new_number = next_invoice_number(self.invoice.issue_date.year, self.registry)
            if not messagebox.askyesno(
                "Vystavit pod novým číslem",
                f"Upravená faktura bude vystavena jako {new_number}.\n"
                f"Původní faktura {registry_entry['number']} zůstane beze změny v historii.\n\n"
                "Pokračovat?",
                parent=self,
            ):
                return False
        pdf_path = (
            self.issued_dir / f"{new_number}.pdf"
            if new_number is not None
            else Path(registry_entry["pdf_path"])
        )
        try:
            invoice = self.invoice
            if update_supplier:
                invoice = deepcopy(self.invoice)
                invoice.supplier = self.config_manager.supplier()
            updated = regenerate_issued_invoice(
                invoice,
                registry_entry,
                self.registry,
                self.asset_dir,
                self.issued_dir,
                new_number=new_number,
            )
        except Exception as exc:
            messagebox.showerror("Přegenerování se nezdařilo", str(exc), parent=self)
            return False

        self.invoice = updated
        self.editing_issued_entry = None
        self.dirty = False
        self.refresh_all()
        if messagebox.askyesno(
            "Faktura přegenerována",
            f"Faktura {updated.number} byla uložena.\nChcete otevřít její PDF?",
            parent=self,
        ):
            os.startfile(str(pdf_path))
        return True

    def open_settings(self):
        SettingsWindow(self, self.config_manager, self.refresh_settings)

    def refresh_settings(self):
        config = self.config_manager.load()
        issued_dir = Path(config["directories"]["issued"])
        if issued_dir.resolve() != self.issued_dir.resolve() and self.invoice.status == "Rozpracovaná":
            number = self.number_entry.get().strip()
            if number == next_invoice_number(date.today().year, self.registry):
                new_number = next_invoice_number(date.today().year, IssuedInvoiceRegistry(issued_dir / "registry.json"))
                self.number_entry.delete(0, "end")
                self.number_entry.insert(0, new_number)
                if self.vs_entry.get().strip() == "".join(ch for ch in number if ch.isdigit()):
                    self.vs_entry.delete(0, "end")
                    self.vs_entry.insert(0, "".join(ch for ch in new_number if ch.isdigit()))
        self.config = config
        self.drafts_dir = Path(config["directories"]["drafts"])
        self.issued_dir = issued_dir
        self.registry = IssuedInvoiceRegistry(issued_dir / "registry.json")
        self.refresh_supplier_settings()

    def refresh_supplier_settings(self):
        if self.invoice.status == "Rozpracovaná":
            configured_supplier = self.config_manager.supplier()
            if self.invoice.source_path:
                for field in ("logo_path", "iban", "bank_account", "bank_code"):
                    setattr(self.invoice.supplier, field, getattr(configured_supplier, field))
            else:
                self.invoice.supplier = configured_supplier
            supplier = self.invoice.supplier
            self.supplier_label.configure(
                text=f"{supplier.name or '(neudáno)'}\n{supplier.street} {supplier.city}\nIČO: {supplier.ico}"
            )
            self.mark_dirty()

    def open_history(self):
        HistoryWindow(self, self.registry, self.load_copy, self.load_issued_for_edit)

    def open_about(self):
        AboutWindow(self)

    def load_copy(self, invoice):
        if not self.confirm_unsaved():
            return
        self.editing_issued_entry = None
        self.invoice = invoice
        self.dirty = True
        self.refresh_all()

    def load_issued_for_edit(self, invoice: Invoice, registry_entry: dict) -> bool:
        if not self.confirm_unsaved():
            return False
        if invoice.status != "Vystavená":
            messagebox.showwarning("Nelze upravit", "Vybraný doklad není vystavená faktura.")
            return False
        if invoice.uuid != registry_entry.get("uuid") or invoice.number != registry_entry.get("number"):
            messagebox.showerror(
                "Nesouhlasí záznam",
                "Faktura neodpovídá záznamu v registru. Nelze ji bezpečně upravit.",
            )
            return False
        self.invoice = invoice
        self.editing_issued_entry = dict(registry_entry)
        self.dirty = False
        self.refresh_all()
        self.lift()
        self.focus_force()
        return True

    def close_app(self):
        if self.confirm_unsaved():
            self.destroy()
