"""Excel exporter tests — read the workbook back and verify structure."""

from __future__ import annotations

from openpyxl import load_workbook

from amazon_catalog.config import CategoryConfig, ScriptConfig
from amazon_catalog.demo import build_demo_result
from amazon_catalog.exporter import write_catalog, write_csv


def make_config(**overrides) -> ScriptConfig:
    config = ScriptConfig(
        affiliate_tag="mytag-20",
        categories=[CategoryConfig(name="Electronics", keyword="electronics")],
        **overrides,
    )
    config.validate()
    return config


def test_write_catalog_structure(tmp_path):
    result = build_demo_result(make_config(products_per_category=5))
    path = write_catalog(result, str(tmp_path / "catalog.xlsx"))

    book = load_workbook(path)
    assert book.sheetnames == ["Catalog", "Summary", "Categories"]

    sheet = book["Catalog"]
    headers = [cell.value for cell in sheet[1]]
    for expected in ("Category", "ASIN", "Product Name", "Description", "Price",
                     "Image URL", "Product URL", "Affiliate URL"):
        assert expected in headers

    # 5 products -> 6 rows including header
    assert sheet.max_row == 6
    affiliate_col = headers.index("Affiliate URL") + 1
    assert "tag=mytag-20" in sheet.cell(row=2, column=affiliate_col).value
    assert sheet.freeze_panes == "D2"


def test_write_catalog_with_no_products(tmp_path):
    result = build_demo_result(make_config(products_per_category=1))
    result.products = []
    path = write_catalog(result, str(tmp_path / "empty.xlsx"))
    book = load_workbook(path)
    assert book["Catalog"].max_row == 1


def test_csv_export_matches_columns(tmp_path):
    result = build_demo_result(make_config(products_per_category=3))
    path = write_csv(result, str(tmp_path / "catalog.csv"))
    lines = open(path, encoding="utf-8-sig").read().splitlines()
    assert len(lines) == 4
    assert lines[0].startswith("Category,Rank,ASIN,Product Name")


def test_output_directory_is_created(tmp_path):
    result = build_demo_result(make_config(products_per_category=2))
    nested = tmp_path / "deep" / "nested" / "catalog.xlsx"
    write_catalog(result, str(nested))
    assert nested.exists()
