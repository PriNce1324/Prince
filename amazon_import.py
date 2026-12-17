"""Auto-import top products from Amazon Best Sellers into the catalog.

Fills `catalog/products.csv` with ranked Best Sellers so the Linktree can
show "maximum products" without manual ASIN entry:

  * each entry in `bestsellers.json` maps an Amazon Best Sellers department
    to one of our Linktree collections
  * top N products per department (config: import.limit_per_category)
    are appended with status=publish, priority=50 (manual rows keep priority)
  * duplicates by ASIN are never re-imported; the catalog is capped at
    import.max_catalog_rows so it cannot grow without bound
  * Amazon robot-check pages abort that category with a clear error instead
    of importing garbage

Playwright is imported lazily — the pure helpers below are unit-tested
without a browser, and the sandbox/CI decides whether the browser runs.
"""
from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path

DEFAULT_CATEGORIES_FILE = Path("bestsellers.json")
DEFAULT_CATALOG_FILE = Path("catalog/products.csv")

CATALOG_COLUMNS = ["asin", "url", "title", "collection", "status",
                   "priority", "image_url", "note"]

ASIN_IN_URL_RE = re.compile(r"/(?:dp|gp/product|gp/offer-listing)/([A-Z0-9]{10})(?:[/?#&]|$)",
                            re.IGNORECASE)
AUTO_PRIORITY = "50"
MIN_TITLE_LEN = 5
MAX_TITLE_LEN = 110


# ----------------------------------------------------------------- pure helpers

def load_categories(path: Path | str = DEFAULT_CATEGORIES_FILE) -> list[dict]:
    import json

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    categories = data.get("categories") or []
    if not categories:
        raise ValueError(f"no categories found in {path}")
    return categories


def extract_asin(url: str) -> str | None:
    """ASIN from any Amazon product URL form, or None."""
    if not url:
        return None
    match = ASIN_IN_URL_RE.search(url)
    return match.group(1).upper() if match else None


def clean_title(text: str, limit: int = MAX_TITLE_LEN) -> str:
    """Collapse whitespace and trim product titles scraped from image alt text."""
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rsplit(" ", 1)[0] + "…"


def read_catalog_rows(path: Path | str = DEFAULT_CATALOG_FILE) -> list[dict]:
    path = Path(path)
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return [{k: (v or "").strip() for k, v in row.items() if k}
                for row in csv.DictReader(fh)]


def existing_asins(path: Path | str = DEFAULT_CATALOG_FILE) -> set[str]:
    """Every ASIN already present (published or not — never re-import)."""
    return {r["asin"].upper() for r in read_catalog_rows(path) if r.get("asin")}


def candidates_from_pairs(
    pairs: list[tuple[str, str]],
    *,
    collection: str,
    category_name: str,
    seen: set[str],
    limit: int,
    imported_on: str = "",
    stats: dict | None = None,
) -> list[dict]:
    """Turn (href, alt-text) pairs from a Best Sellers page into catalog rows.

    Pure and deterministic: page order = rank order, so the first `limit`
    unseen ASINs win. `seen` is updated in place to prevent double imports
    across categories in the same run.
    """
    when = imported_on or date.today().isoformat()
    rows: list[dict] = []
    for href, alt in pairs:
        if len(rows) >= limit:
            break
        asin = extract_asin(href or "")
        if not asin:
            continue
        if asin in seen:
            if stats is not None:
                stats["already_seen"] = stats.get("already_seen", 0) + 1
            continue
        title = clean_title(alt)
        if len(title) < MIN_TITLE_LEN:
            continue  # nav/placeholder anchors ("See more", empty imgs, ...)
        seen.add(asin)
        rows.append({
            "asin": asin,
            "url": "",
            "title": title,
            "collection": collection,
            "status": "publish",
            "priority": AUTO_PRIORITY,
            "image_url": "",
            "note": f"auto-imported {when} from {category_name}",
        })
    return rows


def append_rows(path: Path | str, rows: list[dict]) -> int:
    """Append rows to the catalog CSV (creating it with a header if new)."""
    if not rows:
        return 0
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.is_file()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CATALOG_COLUMNS,
                                extrasaction="ignore")
        if new_file:
            writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in CATALOG_COLUMNS})
    return len(rows)


# ------------------------------------------------------------ browser import

def _is_challenge(page) -> bool:
    title = (page.title() or "").lower()
    if "robot check" in title or "captcha" in title:
        return True
    try:
        return page.locator("#captchacharacters").count() > 0
    except Exception:  # noqa: BLE001
        return False


def _collect_pairs(page) -> list[tuple[str, str]]:
    """(href, title) for every product card link on the Best Sellers page."""
    return page.eval_on_selector_all(
        "a[href*='/dp/']",
        """els => els.map(a => {
            const img = a.querySelector('img');
            return [a.href, (img && img.alt) || a.textContent || ''];
        })""",
    )


def run_import(
    config: dict,
    catalog_path: Path | str = DEFAULT_CATALOG_FILE,
    categories_path: Path | str = DEFAULT_CATEGORIES_FILE,
    *,
    headless: bool = True,
    limit_per_category: int | None = None,
    max_catalog_rows: int | None = None,
) -> dict:
    """Import Best Sellers into the catalog. Returns a report dict.

    Never raises for per-category problems — they are collected in
    `errors` so one blocked department cannot kill the whole run.
    """
    import_settings = config.get("import") or {}
    limit = int(limit_per_category
                if limit_per_category is not None
                else import_settings.get("limit_per_category", 8))
    max_rows = int(max_catalog_rows
                   if max_catalog_rows is not None
                   else import_settings.get("max_catalog_rows", 200))

    categories = load_categories(categories_path)
    report: dict = {"ok": True, "imported": 0, "skipped_existing": 0,
                    "per_category": {}, "errors": []}

    current_rows = read_catalog_rows(catalog_path)
    if len(current_rows) >= max_rows:
        report["note"] = (f"catalog already at {len(current_rows)} rows "
                          f"(max {max_rows}) — nothing imported")
        return report

    seen = existing_asins(catalog_path)
    scrape_stats = {"already_seen": 0}

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        report["ok"] = False
        report["error"] = ("playwright is not installed — run: "
                           "pip install -r requirements.txt && "
                           "python -m playwright install --with-deps chromium")
        return report

    budget = max_rows - len(current_rows)
    new_rows: list[dict] = []
    today = date.today().isoformat()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=headless)
        context = browser.new_context(
            viewport={"width": 1440, "height": 1000},
            locale="en-US",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
        )
        page = context.new_page()
        for category in categories:
            if len(new_rows) >= budget:
                break
            cat_id = category.get("id", "?")
            try:
                page.goto(category["url"], wait_until="domcontentloaded",
                          timeout=45_000)
                page.wait_for_timeout(1_500)
                if _is_challenge(page):
                    report["errors"].append(
                        f"{cat_id}: Amazon robot-check page — skipped "
                        f"(try again later or from another network)")
                    continue
                pairs = _collect_pairs(page)
                per_cat = min(limit, budget - len(new_rows))
                rows = candidates_from_pairs(
                    pairs,
                    collection=category.get("collection") or "kitchen",
                    category_name=category.get("name") or cat_id,
                    seen=seen,
                    limit=per_cat,
                    imported_on=today,
                    stats=scrape_stats,
                )
                new_rows.extend(rows)
                report["per_category"][cat_id] = len(rows)
            except Exception as exc:  # noqa: BLE001 - isolate failures
                report["errors"].append(f"{cat_id}: {exc}")
        browser.close()

    append_rows(catalog_path, new_rows)
    report["imported"] = len(new_rows)
    report["skipped_existing"] = scrape_stats.get("already_seen", 0)
    if report["errors"] and not new_rows:
        report["ok"] = False
    return report
