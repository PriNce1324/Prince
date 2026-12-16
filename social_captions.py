"""Social caption builders for the daily Linktree shop promotion.

Platform rules baked in:
  * Instagram captions cap at 2,200 characters and links are NOT clickable —
    posts send people to the "link in bio" (the Linktree).
  * Facebook posts CAN carry a clickable URL, so the Linktree URL is included
    directly.
  * The Amazon Associates disclosure is appended to every post.
"""
from __future__ import annotations

from datetime import date

from linktree_plan import LinkItem, short_title

IG_MAX_CHARS = 2200
IG_MAX_HASHTAGS = 30
FB_MAX_CHARS = 5000

DEFAULT_HASHTAGS = ["amazonfinds", "amazonfavorites", "shoppingfinds", "linkinbio"]


def clean_hashtags(tags) -> list[str]:
    """Normalize to lowercase alphanumeric hashtags, de-duplicated, capped."""
    seen: set[str] = set()
    out: list[str] = []
    for raw in list(tags or []) + DEFAULT_HASHTAGS:
        tag = "".join(ch for ch in str(raw).lower() if ch.isalnum())
        if tag and tag not in seen:
            seen.add(tag)
            out.append(tag)
    return out[:IG_MAX_HASHTAGS]


def hashtag_line(tags) -> str:
    return " ".join(f"#{t}" for t in clean_hashtags(tags))


def _edit_list(titles: list[str], limit: int = 4) -> str:
    picks = [short_title(t, 32) for t in titles[:limit]]
    return " · ".join(picks)


def instagram_caption(
    featured_title: str,
    handle: str,
    hashtags,
    disclosure: str,
    product_titles: list[str] | None = None,
) -> str:
    """Instagram caption: tease the edit, point to the bio link, hashtag, disclose."""
    headline = f"✨ {featured_title} — my latest finds are live!\n\n"
    body = (
        f"I pulled my favorite {featured_title.lower()} picks into one easy list. "
        f"Tap the link in bio to open my shop and grab your favorites 🛒\n"
    )
    edit = ""
    if product_titles:
        edit = f"\nIn this edit: {_edit_list(product_titles)}\n"
    tags = "\n" + hashtag_line(hashtags) + "\n"
    tail = f"\n{disclosure}" if disclosure else ""

    caption = headline + body + edit + tags + tail
    # Trim gracefully: hashtags first, then the edit list, never the CTA.
    while len(caption) > IG_MAX_CHARS:
        if caption.count("#") > 4:
            parts = caption.split(" ")
            caption = " ".join(p for p in parts if not p.startswith("#"))
        elif edit and caption.count(" · ") > 1:
            caption = caption.replace(edit, "\n", 1)
            edit = ""
        else:
            caption = caption[: IG_MAX_CHARS - 1] + "…"
            break
    return caption.strip()


def facebook_caption(
    featured_title: str,
    linktree_url: str,
    disclosure: str,
    product_titles: list[str] | None = None,
) -> str:
    """Facebook caption: direct clickable Linktree URL + optional edit list."""
    lines = [
        f"🏡 {featured_title}",
        "",
        "Fresh finds, all in one place →",
        linktree_url,
    ]
    if product_titles:
        lines += ["", f"In this edit: {_edit_list(product_titles)}"]
    if disclosure:
        lines += ["", disclosure]
    caption = "\n".join(lines)
    if len(caption) > FB_MAX_CHARS:
        caption = caption[: FB_MAX_CHARS - 1] + "…"
    return caption


def daily_post(
    plan: list[LinkItem],
    config: dict,
    collections_cfg: dict,
    day: date,
    linktree_url: str,
) -> dict:
    """Build the day's social payload from a validated plan."""
    featured = next((i for i in plan if i.kind == "featured"), None)
    if featured is None:
        raise ValueError("plan has no featured collection link")
    collections = collections_cfg.get("collections") or []
    collection = next(
        (c for c in collections if c.get("id") == featured.collection_id), {}
    )
    featured_title = featured.title.lstrip("⭐ ").strip()
    hashtags = list(collection.get("hashtags") or []) + [
        c for c in (collection.get("title") or "").replace("&", " ").split() if len(c) > 4
    ]
    product_titles = [i.title for i in plan if i.kind == "product"]
    handle = (config.get("linktree") or {}).get("handle") or "my"
    disclosure = config.get("disclosure") or ""

    return {
        "date": day.isoformat(),
        "featured_collection": featured.collection_id,
        "featured_title": featured_title,
        "linktree_url": linktree_url,
        "hashtags": clean_hashtags(hashtags),
        "product_titles": product_titles,
        "instagram": instagram_caption(
            featured_title, handle, hashtags, disclosure, product_titles
        ),
        "facebook": facebook_caption(
            featured_title, linktree_url, disclosure, product_titles
        ),
    }
