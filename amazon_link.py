"""Amazon affiliate URL helpers for the Linktree shop automation.

Pure stdlib — no network calls. All URLs produced here are plain
`amazon.<marketplace>` product/search links with the Associates tag attached,
so they work directly on a Linktree button.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, quote, quote_plus, urlencode, urlparse, urlunparse

DEFAULT_TAG = "everblisslife-20"
DEFAULT_MARKETPLACE = "com"

# ASINs are exactly 10 alphanumeric characters (B0... for most non-book items).
ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")


def normalize_asin(value: str | None) -> str | None:
    """Return a canonical upper-case ASIN, or None when it is not one."""
    if not value:
        return None
    candidate = str(value).strip().upper()
    return candidate if ASIN_RE.match(candidate) else None


def is_amazon_url(url: str) -> bool:
    """True for amazon.* marketplace URLs and amzn.to short links."""
    if not url:
        return False
    host = (urlparse(url).hostname or "").lower()
    return "amazon." in host or host == "amzn.to"


def with_tag(url: str, tag: str = DEFAULT_TAG) -> str:
    """Attach/replace the Associates tag on an Amazon URL.

    Non-Amazon URLs and amzn.to short links are returned unchanged — short
    links are already tagged when they are created via SiteStripe.
    """
    if not url or not tag or not is_amazon_url(url):
        return url
    parsed = urlparse(url)
    if (parsed.hostname or "").lower() == "amzn.to":
        return url
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query["tag"] = tag
    return urlunparse(parsed._replace(query=urlencode(query)))


def product_url(
    asin: str = "",
    url: str = "",
    tag: str = DEFAULT_TAG,
    marketplace: str = DEFAULT_MARKETPLACE,
) -> str:
    """Build the affiliate URL for a catalog row (ASIN wins over a direct URL)."""
    clean_asin = normalize_asin(asin)
    if clean_asin:
        return f"https://www.amazon.{marketplace}/dp/{clean_asin}?tag={quote(tag)}"
    if url:
        return with_tag(url.strip(), tag)
    raise ValueError("catalog row needs either an asin or a url")


def search_url(
    query: str,
    tag: str = DEFAULT_TAG,
    marketplace: str = DEFAULT_MARKETPLACE,
) -> str:
    """Amazon search results URL carrying the Associates tag (used for
    collection buttons that do not point at one specific product)."""
    clean = quote_plus(str(query).strip())
    base = f"https://www.amazon.{marketplace}/s?k={clean}"
    return with_tag(base, tag)


def affiliate_link(
    row: dict,
    tag: str = DEFAULT_TAG,
    marketplace: str = DEFAULT_MARKETPLACE,
) -> str:
    """Affiliate URL for a catalog row dict (`asin` / `url` columns)."""
    return product_url(
        asin=str(row.get("asin") or ""),
        url=str(row.get("url") or ""),
        tag=tag,
        marketplace=marketplace,
    )
