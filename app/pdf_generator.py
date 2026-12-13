from io import BytesIO
from pathlib import Path
from decimal import Decimal
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image

from app.formatting import format_money
from app.models import Invoice
from app.calculations import calculate_invoice, item_net_total


def get_font(asset_dir: Path) -> str:
    font_directories = (asset_dir / "assets" / "fonts", asset_dir / "fonts")
    regular = next((directory / "DejaVuSans.ttf" for directory in font_directories
                    if (directory / "DejaVuSans.ttf").is_file()), None)
    bold = next((directory / "DejaVuSans-Bold.ttf" for directory in font_directories
                 if (directory / "DejaVuSans-Bold.ttf").is_file()), None)
    if regular is None or bold is None:
        raise FileNotFoundError(
            "Nelze najít české PDF fonty assets/fonts/DejaVuSans.ttf "
            "a assets/fonts/DejaVuSans-Bold.ttf."
        )
    pdfmetrics.registerFont(TTFont("Czech", str(regular)))
    pdfmetrics.registerFont(TTFont("Czech-Bold", str(bold)))
    return "Czech"


def generate_pdf(invoice: Invoice, output_path: Path, asset_dir: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    totals = calculate_invoice(invoice)
    font = get_font(asset_dir)
    bold_font = "Czech-Bold" if font == "Czech" else "Helvetica-Bold"
    styles = getSampleStyleSheet()
    normal = ParagraphStyle("normal", parent=styles["Normal"], fontName=font, fontSize=9, leading=12)
    small = ParagraphStyle("small", parent=normal, fontSize=8)
    small_right = ParagraphStyle("small_right", parent=small, alignment=TA_RIGHT)
    column_heading = ParagraphStyle("column_heading", parent=small, fontName=bold_font)
    column_heading_right = ParagraphStyle("column_heading_right", parent=column_heading, alignment=TA_RIGHT)
    header_right = ParagraphStyle("header_right", parent=normal, alignment=TA_RIGHT)
    title = ParagraphStyle("title", parent=normal, fontName=bold_font, fontSize=20, textColor=colors.HexColor("#303536"))

    doc = SimpleDocTemplate(str(output_path), pagesize=A4,
                            rightMargin=18*mm, leftMargin=18*mm,
                            topMargin=18*mm, bottomMargin=18*mm)
    story = []
    number = Paragraph(f"<b>Číslo:</b> {escape(invoice.number)}", header_right)
    if invoice.supplier.logo_path:
        logo_path = Path(invoice.supplier.logo_path)
        if not logo_path.is_file():
            raise FileNotFoundError(f"Soubor s logem nebyl nalezen: {logo_path}")
        logo = Image(str(logo_path), width=38*mm, height=22*mm, kind="proportional")
        header = Table(
            [[logo, Paragraph("FAKTURA", title), number]],
            colWidths=[43*mm, 65*mm, 66*mm],
        )
        header.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (2, 0), (2, 0), "RIGHT"),
        ]))
    else:
        header = Table(
            [[Paragraph("FAKTURA", title), number]],
            colWidths=[100*mm, 74*mm],
        )
        header.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ]))
    story.append(header)
    story.append(Spacer(1, 5*mm))

    supplier_lines = "<br/>".join(escape(line) for line in filter(None, [
        invoice.supplier.name, invoice.supplier.street,
        f"{invoice.supplier.postal_code} {invoice.supplier.city}",
        f"IČO: {invoice.supplier.ico}" if invoice.supplier.ico else "",
        f"DIČ: {invoice.supplier.dic}" if invoice.supplier.dic else "",
    ]))
    customer_lines = "<br/>".join(escape(line) for line in filter(None, [
        invoice.customer.name, invoice.customer.street,
        f"{invoice.customer.postal_code} {invoice.customer.city}",
        f"IČO: {invoice.customer.ico}" if invoice.customer.ico else "",
        f"DIČ: {invoice.customer.dic}" if invoice.customer.dic else "",
    ]))
    parties = Table([
        [Paragraph("<b>DODAVATEL</b>", normal), Paragraph("<b>ODBĚRATEL</b>", normal)],
        [Paragraph(supplier_lines, normal), Paragraph(customer_lines, normal)]
    ], colWidths=[87*mm, 87*mm])
    parties.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                 ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.HexColor("#A5CBB7")),
                                 ("BOTTOMPADDING", (0, 0), (-1, 0), 5)]))
    story += [parties, Spacer(1, 5*mm)]

    dates = [
        ["Datum vystavení", invoice.issue_date.strftime("%d.%m.%Y")],
        ["Datum splatnosti", invoice.due_date.strftime("%d.%m.%Y") if invoice.due_date else ""],
    ]
    if invoice.service_date:
        dates.insert(1, ["Datum plnění", invoice.service_date.strftime("%d.%m.%Y")])
    payment = [
        ["Způsob úhrady", invoice.payment_method],
        ["Variabilní symbol", invoice.variable_symbol],
    ]
    meta = [
        (dates[index] if index < len(dates) else ["", ""])
        + (payment[index] if index < len(payment) else ["", ""])
        for index in range(max(len(dates), len(payment)))
    ]
    meta_table = Table(meta, colWidths=[38*mm, 49*mm, 38*mm, 49*mm])
    meta_table.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), font),
                                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                                    ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#555555")),
                                    ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#555555")),
                                    ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [meta_table, Spacer(1, 5*mm)]

    item_data = [[Paragraph("Název", column_heading), Paragraph("Množství", column_heading_right),
                  Paragraph("Jednotka", column_heading_right), Paragraph("Cena za jednotku", column_heading_right),
                  Paragraph("Sazba", column_heading_right), Paragraph("Celkem", column_heading_right)]]
    for item in invoice.items:
        item_data.append([
            Paragraph(escape(item.name).replace("\n", "<br/>"), small),
            Paragraph(escape(str(item.quantity).replace(".", ",")), small_right),
            Paragraph(escape(item.unit), small_right),
            Paragraph(format_money(item.unit_price), small_right),
            Paragraph(f"{item.vat_rate.quantize(Decimal('1'))} %" if invoice.supplier.vat_payer else "—", small_right),
            Paragraph(format_money(item_net_total(item.quantity, item.unit_price)), small_right),
        ])
    item_table = Table(item_data, colWidths=[64*mm, 18*mm, 17*mm, 28*mm, 15*mm, 32*mm], repeatRows=1)
    item_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DCEDE4")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#303536")),
        ("FONTNAME", (0, 0), (-1, 0), bold_font),
        ("FONTNAME", (0, 1), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C7CFCB")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [item_table, Spacer(1, 5*mm)]

    summary = [["Součet položek", format_money(totals.net_total)],
               ["DPH", format_money(totals.vat_total)],
               ["Celkem k úhradě", format_money(totals.gross_total)]]
    summary_table = Table(summary, colWidths=[48*mm, 42*mm])
    summary_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTNAME", (0, -1), (-1, -1), bold_font),
        ("FONTSIZE", (0, -1), (-1, -1), 12),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("TEXTCOLOR", (0, -1), (-1, -1), colors.HexColor("#2F7D56")),
        ("LINEABOVE", (0, -1), (-1, -1), 1, colors.HexColor("#A5CBB7")),
    ]))
    payment_details = []
    if invoice.payment_method == "Bankovní převod":
        from app.qr_payment import build_spd, create_qr, czech_account_to_iban

        bank_account_input = invoice.supplier.bank_account.strip()
        if bank_account_input:
            iban = czech_account_to_iban(
                bank_account_input,
                invoice.supplier.bank_code.strip(),
            )
        else:
            iban = invoice.supplier.iban.strip()

        if iban:
            spd = build_spd(iban, totals.gross_total, invoice.variable_symbol)
            qr_image = create_qr(spd)
            qr_buffer = BytesIO()
            qr_image.save(qr_buffer, format="PNG")
            qr_buffer.seek(0)
            bank_account = invoice.supplier.bank_account.strip()
            bank_code = invoice.supplier.bank_code.strip()
            if bank_account and bank_code and "/" not in bank_account:
                bank_account = f"{bank_account}/{bank_code}"
            bank_details = bank_account or f"IBAN: {iban}"
            payment_details += [
                Image(qr_buffer, width=32*mm, height=32*mm, hAlign="LEFT"),
                Spacer(1, 2*mm),
                Paragraph(f"<b>Bankovní spojení:</b> {escape(bank_details)}", small),
            ]
        else:
            payment_details += [
                Paragraph(
                    "QR platbu nelze vytvořit: doplňte IBAN nebo číslo účtu "
                    "a kód banky v Nastavení.",
                    small,
                ),
            ]
    if invoice.supplier.vat_payer:
        payment_details += [Spacer(1, 3*mm), Paragraph("<b>Rekapitulace DPH:</b>", small)]
        for rate, vat in totals.vat_recap.items():
            payment_details.append(Paragraph(f"DPH {escape(rate)}: {format_money(vat)}", small))
    else:
        payment_details += [Spacer(1, 3*mm), Paragraph("Dodavatel není plátcem DPH.", small)]

    totals_block = Table([[payment_details, summary_table]], colWidths=[78*mm, 96*mm])
    totals_block.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    story.append(totals_block)
    if invoice.note:
        story += [Spacer(1, 5*mm), Paragraph("<b>Poznámka:</b>", normal),
                  Paragraph(escape(invoice.note).replace("\n", "<br/>"), normal)]
    doc.build(story)
    return output_path
