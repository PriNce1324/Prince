"""Excel exporter: a polished, filterable catalog workbook.

Sheets:
  1. Catalog      – one row per product, frozen header, autofilter, hyperlinks
  2. Summary      – run metadata and per-category counts
  3. Categories   – category reference sheet
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import Iterable, List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from .models import CatalogResult, Product

HEADER_FILL = PatternFill("solid", fgColor="232F3E")  # Amazon navy
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
ZEBRA_FILL = PatternFill("solid", fgColor="F7F8F9")
MONEY = '"$"#,##0.00'
THIN = Side(style="thin", color="D5D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

COLUMNS = [
    ("Category", "category", 26, None),
    ("Rank", "rank", 8, "0"),
    ("ASIN", "asin", 14, None),
    ("Product Name", "title", 62, None),
    ("Description", "description", 90, None),
    ("Price", "price_value", 12, MONEY),
    ("Price (as shown)", "price_text", 16, None),
    ("Currency", "currency", 10, None),
    ("Rating", "rating", 9, "0.0"),
    ("Reviews", "reviews", 10, "#,##0"),
    ("Image URL", "image_url", 46, None),
    ("Product URL", "product_url", 42, None),
    ("Affiliate URL", "affiliate_url", 58, None),
    ("Scraped At (UTC)", "scraped_at", 20, None),
]


def _safe_sheet_name(name: str) -> str:
    for char in "[]:*?/\\":
        name = name.replace(char, "-")
    return name[:31] or "Catalog"


def write_catalog(result: CatalogResult, path: str) -> str:
    """Write *result* to an .xlsx file and return the absolute path."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)

    workbook = Workbook()
    catalog = workbook.active
    catalog.title = "Catalog"
    _write_catalog_sheet(catalog, result.products)
    _write_summary_sheet(workbook.create_sheet("Summary"), result)
    _write_categories_sheet(workbook.create_sheet("Categories"), result)

    temp = f"{path}.partial.xlsx"
    workbook.save(temp)
    os.replace(temp, path)
    return os.path.abspath(path)


def _write_catalog_sheet(sheet, products: Iterable[Product]) -> None:
    products = list(products)

    for index, (header, _key, width, _fmt) in enumerate(COLUMNS, start=1):
        cell = sheet.cell(row=1, column=index, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center", horizontal="left", wrap_text=True)
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.row_dimensions[1].height = 24
    sheet.freeze_panes = "D2"

    for row_index, product in enumerate(products, start=2):
        for col_index, (header, key, _width, fmt) in enumerate(COLUMNS, start=1):
            value = getattr(product, key, "")
            if key in {"price_value", "rating"} and value is None:
                value = None
            cell = sheet.cell(row=row_index, column=col_index, value=value)
            cell.alignment = Alignment(vertical="top", wrap_text=header in {"Product Name", "Description"})
            cell.border = BORDER
            if fmt:
                cell.number_format = fmt
            if row_index % 2 == 0:
                cell.fill = ZEBRA_FILL
            if key in {"product_url", "affiliate_url", "image_url"} and value:
                cell.hyperlink = value
                cell.font = Font(color="0F6CBD", underline="single")
            elif key == "affiliate_url" and not value:
                cell.value = ""
        sheet.row_dimensions[row_index].height = 30

    if products:
        last_col = get_column_letter(len(COLUMNS))
        table = Table(displayName="CatalogTable", ref=f"A1:{last_col}{len(products) + 1}")
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleLight9",
            showRowStripes=False,
            showColumnStripes=False,
            showFirstColumn=False,
            showLastColumn=False,
        )
        sheet.add_table(table)
    sheet.sheet_view.showGridLines = False
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{max(len(products) + 1, 2)}"


def _write_summary_sheet(sheet, result: CatalogResult) -> None:
    sheet.sheet_view.showGridLines = False
    sheet.column_dimensions["A"].width = 28
    sheet.column_dimensions["B"].width = 46

    title = sheet.cell(row=1, column=1, value="Amazon Affiliate Catalog")
    title.font = Font(size=16, bold=True, color="232F3E")
    sheet.merge_cells("A1:B1")

    meta: List[tuple] = [
        ("Generated", datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")),
        ("Run started", result.started_at),
        ("Run finished", result.finished_at),
        ("Products", result.total_products),
        ("Categories", len(result.categories)),
        ("Engine", result.engine),
    ]
    row = 3
    for label, value in meta:
        key_cell = sheet.cell(row=row, column=1, value=label)
        key_cell.font = Font(bold=True)
        sheet.cell(row=row, column=2, value=value)
        row += 1

    row += 1
    header = ["Category", "Collected", "Target", "Pages", "Status", "Notes"]
    widths = [28, 11, 9, 8, 12, 60]
    for index, (name, width) in enumerate(zip(header, widths), start=1):
        cell = sheet.cell(row=row, column=index, value=name)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        sheet.column_dimensions[get_column_letter(index)].width = width
    header_row = row
    row += 1
    for stats in result.categories:
        sheet.cell(row=row, column=1, value=stats.name)
        sheet.cell(row=row, column=2, value=stats.collected)
        sheet.cell(row=row, column=3, value=stats.target)
        sheet.cell(row=row, column=4, value=stats.pages_fetched)
        sheet.cell(row=row, column=5, value=stats.status)
        sheet.cell(row=row, column=6, value=stats.message)
        row += 1

    if result.warnings:
        row += 1
        cell = sheet.cell(row=row, column=1, value="Warnings")
        cell.font = Font(bold=True, color="B00020")
        row += 1
        for warning in result.warnings:
            sheet.cell(row=row, column=1, value=warning)
            sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
            row += 1

    sheet.freeze_panes = f"A{header_row + 1}"


def _write_categories_sheet(sheet, result: CatalogResult) -> None:
    sheet.sheet_view.showGridLines = False
    headers = ["Category", "Collected", "Target", "Status"]
    for index, name in enumerate(headers, start=1):
        cell = sheet.cell(row=1, column=index, value=name)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        sheet.column_dimensions[get_column_letter(index)].width = [30, 12, 10, 14][index - 1]
    for row_index, stats in enumerate(result.categories, start=2):
        sheet.cell(row=row_index, column=1, value=stats.name)
        sheet.cell(row=row_index, column=2, value=stats.collected)
        sheet.cell(row=row_index, column=3, value=stats.target)
        sheet.cell(row=row_index, column=4, value=stats.status)


def write_csv(result: CatalogResult, path: str) -> str:
    """Convenience CSV export (same columns as the Catalog sheet)."""
    import csv

    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow([header for header, _key, _width, _fmt in COLUMNS])
        for product in result.products:
            writer.writerow([getattr(product, key, "") for _h, key, _w, _f in COLUMNS])
    return os.path.abspath(path)
