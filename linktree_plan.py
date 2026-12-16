"""Linktree link-plan builder.

Turns the product catalog + themed collections into the exact ordered list of
buttons that should sit on the Linktree profile:

    1. the featured collection of the day (rotates daily)
    2. that collection's products (budgeted)
    3. every other collection
    4. remaining products up to the daily budget
    5. social links (Pinterest / Instagram / Facebook / TikTok / YouTube)

Everything here is pure logic: no network, no Playwright — fully unit-testable.
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from amazon_link import affiliate_link, is_amazon_url, product_url, search_url

DEFAULT_CONFIG_FILE = Path("config.json")
DEFAULT_COLLECTIONS_FILE = Path("collections.json")
DEFAULT_CATALOG_FILE = Path("catalog/products.csv")

MAX_TITLE = 40          # Linktree button titles stay short & scannable
MAX_PLAN_LINKS = 60     # soft ceiling; the profile should not become a wall

SOCIAL_ORDER = ["pinterest", "instagram", "facebook", "tiktok", "youtube"]
SOCIAL_LABELS = {
    "pinterest": "Pinterest",
    "instagram": "Instagram",
    "facebook": "Facebook",
    "tiktok": "TikTok",
    "youtube": "YouTube",
}


@dataclass(frozen=True)
class LinkItem:
    """One button on the Linktree profile."""

    kind: str            # featured | collection | product | social
    title: str
    url: str
    collection_id: str = ""


# --------------------------------------------------------------------------- IO

def load_json(path: Path | str, default=None):
    path = Path(path)
    if not path.is_file():
        if default is not None:
            return default
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def load_config(path: Path | str = DEFAULT_CONFIG_FILE) -> dict:
    return load_json(path, default={}) or {}


def load_collections(path: Path | str = DEFAULT_COLLECTIONS_FILE) -> dict:
    data = load_json(path, default={"collections": []})
    if not data.get("collections"):
        raise ValueError(f"no collections found in {path}")
    return data


def load_catalog(path: Path | str = DEFAULT_CATALOG_FILE) -> list[dict]:
    """Read the product CSV; returns only publishable, link-valid rows."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    rows: list[dict] = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for raw in csv.DictReader(fh):
            row = {k: (v or "").strip() for k, v in raw.items() if k}
            if not row.get("asin") and not row.get("url"):
                continue  # blank template row
            if (row.get("status") or "publish").lower() != "publish":
                continue
            rows.append(row)
    return rows


# ------------------------------------------------------------- plan building

def short_title(text: str, limit: int = MAX_TITLE) -> str:
    """Single-line title trimmed at a word boundary."""
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean
    cut = clean[: limit - 1].rsplit(" ", 1)[0]
    return (cut or clean[: limit - 1]) + "…"


def rotate(seq: list, offset: int) -> list:
    """Deterministic rotation — same date always gives the same order, so
    backup schedule slots can never double-shift the rotation."""
    if not seq:
        return seq
    n = offset % len(seq)
    return seq[n:] + seq[:n]


def featured_for_date(collections: list[dict], day: date) -> str:
    """Which collection is 'featured' on a given day (stable per date)."""
    ids = [c["id"] for c in collections if c.get("id")]
    if not ids:
        raise ValueError("collections list is empty")
    return ids[day.toordinal() % len(ids)]


def group_by_collection(catalog: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for row in catalog:
        grouped.setdefault(row.get("collection") or "uncategorized", []).append(row)
    for rows in grouped.values():
        rows.sort(key=lambda r: (int(_priority(r)), r.get("asin") or r.get("url") or ""))
    return grouped


def _priority(row: dict) -> int:
    try:
        return int(str(row.get("priority") or "99").strip())
    except ValueError:
        return 99


def collection_link(collection: dict, tag: str, marketplace: str) -> str:
    """Collection button URL: explicit `url` wins, else an Amazon search."""
    url = (collection.get("url") or "").strip()
    if url:
        return url
    query = (collection.get("search") or collection.get("title") or "").strip()
    if not query:
        raise ValueError(f"collection {collection.get('id')} has no url/search")
    return search_url(query, tag=tag, marketplace=marketplace)


def social_items(config: dict) -> list[LinkItem]:
    social = config.get("social") or {}
    items = []
    for platform in SOCIAL_ORDER:
        url = str(social.get(platform) or "").strip()
        if url:
            items.append(LinkItem("social", SOCIAL_LABELS[platform], url))
    return items


def build_plan(
    catalog: list[dict],
    collections_cfg: dict,
    config: dict,
    *,
    featured_id: str,
    day: date,
) -> list[LinkItem]:
    """Build the ordered Linktree button list for a given day."""
    amazon = config.get("amazon") or {}
    tag = amazon.get("tag") or ""
    marketplace = amazon.get("marketplace") or "com"
    schedule = config.get("schedule") or {}
    max_products = int(schedule.get("max_products_on_linktree", 8))
    featured_products = int(schedule.get("featured_products_per_day", 3))
    include_social = bool((config.get("linktree") or {}).get("include_social_links", True))

    collections = collections_cfg.get("collections") or []
    by_id = {c["id"]: c for c in collections if c.get("id")}
    if featured_id not in by_id:
        raise ValueError(f"featured collection {featured_id!r} not in collections.json")

    grouped = group_by_collection(catalog)
    items: list[LinkItem] = []

    # 1) featured collection button
    featured = by_id[featured_id]
    items.append(LinkItem(
        "featured",
        short_title(f"⭐ {featured['title']}", MAX_TITLE),
        collection_link(featured, tag, marketplace),
        featured_id,
    ))

    # 2) featured collection's products (rotated by date, budgeted)
    featured_rows = rotate(grouped.get(featured_id, []), day.toordinal())
    product_count = 0
    for row in featured_rows:
        if product_count >= featured_products:
            break
        items.append(_product_item(row, tag, marketplace))
        product_count += 1

    # 3) every other collection, in configured order
    for collection in collections:
        cid = collection.get("id")
        if not cid or cid == featured_id:
            continue
        items.append(LinkItem(
            "collection",
            short_title(collection["title"], MAX_TITLE),
            collection_link(collection, tag, marketplace),
            cid,
        ))

    # 4) remaining products round-robin across collections up to the budget
    queues = []
    for collection in collections:
        cid = collection.get("id")
        if not cid:
            continue
        rows = grouped.get(cid, [])
        if cid == featured_id:
            rows = featured_rows[featured_products:]
        else:
            rows = rotate(rows, day.toordinal())
        if rows:
            queues.append(list(rows))
    while product_count < max_products and any(queues):
        for queue in queues:
            if product_count >= max_products:
                break
            if queue:
                items.append(_product_item(queue.pop(0), tag, marketplace))
                product_count += 1

    # 5) social links last
    if include_social:
        items.extend(social_items(config))

    return _dedupe(items)


def _product_item(row: dict, tag: str, marketplace: str) -> LinkItem:
    title = row.get("title") or row.get("asin") or "Shop this find"
    return LinkItem(
        "product",
        short_title(title, MAX_TITLE),
        affiliate_link(row, tag=tag, marketplace=marketplace),
        row.get("collection") or "",
    )


def _dedupe(items: list[LinkItem]) -> list[LinkItem]:
    seen: set[str] = set()
    out: list[LinkItem] = []
    for item in items:
        if item.url in seen:
            continue
        seen.add(item.url)
        out.append(item)
    return out


# ------------------------------------------------------------- validation & id

def validate_plan(plan: list[LinkItem]) -> list[str]:
    """Return a list of problems (empty list == plan is good to publish)."""
    problems: list[str] = []
    if not plan:
        return ["plan is empty"]
    seen_urls: dict[str, int] = {}
    for idx, item in enumerate(plan, start=1):
        if not item.title.strip():
            problems.append(f"link #{idx}: empty title")
        if not item.url.startswith(("http://", "https://")):
            problems.append(f"link #{idx}: bad url {item.url!r}")
        if item.kind == "product" and not is_amazon_url(item.url):
            problems.append(f"link #{idx}: product url is not an Amazon link ({item.url})")
        if item.url in seen_urls:
            problems.append(
                f"link #{idx}: duplicate of link #{seen_urls[item.url]} ({item.url})"
            )
        seen_urls[item.url] = idx
    if len(plan) > MAX_PLAN_LINKS:
        problems.append(f"plan has {len(plan)} links (max {MAX_PLAN_LINKS})")
    return problems


def plan_fingerprint(plan: list[LinkItem]) -> str:
    """Stable hash of the plan — used to skip no-op Linktree syncs."""
    payload = "\n".join(f"{i.kind}|{i.title}|{i.url}" for i in plan)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def plan_to_dicts(plan: list[LinkItem]) -> list[dict]:
    return [
        {"kind": i.kind, "title": i.title, "url": i.url, "collection": i.collection_id}
        for i in plan
    ]


def product_url_for_test(asin: str, tag: str = "") -> str:  # pragma: no cover
    return product_url(asin=asin, tag=tag)
