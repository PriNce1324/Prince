"""HTML parsing for Amazon search results and product detail pages.

Everything here is pure (HTML in, data out) so it can be tested offline with
saved fixtures and tweaked quickly when Amazon changes its markup.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Tuple
from urllib.parse import quote, unquote, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup, Tag

from .utils import clean_text, truncate

ASIN_RE = re.compile(r"(?:/dp/|/gp/product/|/gp/aw/d/|asin=)([A-Z0-9]{10})", re.IGNORECASE)
PRICE_RE = re.compile(r"(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)")
CURRENCY_SYMBOLS = {"$": "USD", "£": "GBP", "€": "EUR", "¥": "JPY", "₹": "INR"}
IMAGE_MODIFIER_RE = re.compile(r"\._[^./]*_(?=\.(?:jpe?g|png|webp|gif)$)", re.IGNORECASE)


@dataclass
class SearchHit:
    """A single product card from a search results page."""

    asin: str
    title: str = ""
    price_text: str = ""
    price_value: Optional[float] = None
    currency: str = ""
    image_url: str = ""
    url: str = ""
    rating: Optional[float] = None
    reviews: Optional[int] = None
    sponsored: bool = False


@dataclass
class ProductDetail:
    """Fields scraped from the product detail page."""

    title: str = ""
    description: str = ""
    price_text: str = ""
    price_value: Optional[float] = None
    currency: str = ""
    image_url: str = ""
    rating: Optional[float] = None
    reviews: Optional[int] = None
    features: List[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def soup_of(html: str) -> BeautifulSoup:
    try:
        return BeautifulSoup(html or "", "lxml")
    except Exception:  # pragma: no cover - lxml is a hard dependency
        return BeautifulSoup(html or "", "html.parser")


def absolute_url(url: str, base: str) -> str:
    """Make *url* absolute and drop tracking query params."""
    if not url:
        return ""
    url = urljoin(base, url.strip())
    parsed = urlparse(url)
    if "amazon." in parsed.netloc:
        url = urlunparse(parsed._replace(netloc=parsed.netloc.lower()))
    return url


def canonical_product_url(asin: str, marketplace: str) -> str:
    return f"https://{marketplace}/dp/{asin}"


def build_affiliate_url(asin: str, marketplace: str, tag: str, link_code: str = "ll1") -> str:
    """Standard Amazon Associates link for a product."""
    return (
        f"{canonical_product_url(asin, marketplace)}"
        f"?tag={quote(tag)}&linkCode={link_code}&language=en_US&ref_=as_li_ss_tl"
    )


def extract_asin(url: str) -> str:
    match = ASIN_RE.search(unquote(url or ""))
    return match.group(1).upper() if match else ""


def high_res_image(url: str) -> str:
    """Strip Amazon's size modifiers to get the original image."""
    if not url:
        return ""
    return IMAGE_MODIFIER_RE.sub("", url)


def parse_price(text: str) -> Tuple[str, Optional[float], str]:
    """Extract (display text, numeric value, ISO currency) from a price string."""
    raw = clean_text(text)
    if not raw or raw.lower() in {"none", "see price in cart", "unavailable"}:
        return "", None, ""
    if "free" in raw.lower() and "shipping" not in raw.lower():
        return raw, 0.0, "USD"
    currency = ""
    for symbol, code in CURRENCY_SYMBOLS.items():
        if symbol in raw:
            currency = code
            break
    match = re.search(
        r"(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)", raw
    )
    if not match:
        return raw, None, currency
    amount = float(match.group(1).replace(",", ""))
    return raw, amount, currency


def parse_rating(text: str) -> Optional[float]:
    match = re.search(r"(\d(?:\.\d)?)\s*out of\s*5", text or "", re.IGNORECASE)
    return float(match.group(1)) if match else None


def parse_reviews(text: str) -> Optional[int]:
    match = re.search(r"([\d,]{1,12})", text or "")
    if not match:
        return None
    value = int(match.group(1).replace(",", ""))
    return value if value < 1_000_000_000 else None


def _text(node: Optional[Tag]) -> str:
    return clean_text(node.get_text(" ", strip=True)) if node else ""


def _attr(node: Optional[Tag], name: str, default: str = "") -> str:
    if not node:
        return default
    value = node.get(name, default)
    return value if isinstance(value, str) else default


def _first(node: Tag, selectors: Iterable[str]) -> Optional[Tag]:
    for selector in selectors:
        found = node.select_one(selector)
        if found:
            return found
    return None


def _json_ld_blocks(node: Tag) -> List[dict]:
    blocks: List[dict] = []
    for script in node.select('script[type="application/ld+json"]'):
        try:
            payload = json.loads(script.string or "{}")
        except (ValueError, TypeError):
            continue
        for item in payload if isinstance(payload, list) else [payload]:
            if isinstance(item, dict):
                blocks.append(item)
    return blocks


# --------------------------------------------------------------------------- #
# Search results
# --------------------------------------------------------------------------- #
def parse_search_page(html: str, base_url: str, include_sponsored: bool = False) -> List[SearchHit]:
    """Return every product card from an Amazon search results page."""
    soup = soup_of(html)
    cards = soup.select('div[data-component-type="s-search-result"][data-asin]')
    if not cards:  # older / alternate layout
        cards = soup.select("div.s-result-item[data-asin]")

    hits: List[SearchHit] = []
    seen = set()
    for card in cards:
        asin = (card.get("data-asin") or "").strip().upper()
        if not asin or len(asin) != 10 or asin in seen:
            continue

        sponsored = _is_sponsored(card)
        if sponsored and not include_sponsored:
            continue

        title = _text(_first(card, ["h2 span", "h2 a span", "[data-cy='title-recipe'] h2"]))
        if not title:
            title = _attr(_first(card, ["img.s-image"]), "alt")
        if not title:
            continue  # placeholder / empty card

        price_text, price_value, currency = _card_price(card)
        image_url = high_res_image(_attr(_first(card, ["img.s-image"]), "src"))

        link = _first(
            card,
            ["h2 a.a-link-normal", "a.a-link-normal.s-no-outline", "a.a-link-normal", "a[href*='/dp/']"],
        )
        url = absolute_url(_attr(link, "href"), base_url)
        if not extract_asin(url):
            url = canonical_product_url(asin, urlparse(base_url).netloc)

        rating = parse_rating(_attr(_first(card, ["span.a-icon-alt"]), "aria-label"))
        if rating is None:
            rating = parse_rating(_text(_first(card, ["span.a-icon-alt"])))
        reviews = _card_reviews(card)

        seen.add(asin)
        hits.append(
            SearchHit(
                asin=asin,
                title=title,
                price_text=price_text,
                price_value=price_value,
                currency=currency,
                image_url=image_url,
                url=url,
                rating=rating,
                reviews=reviews,
                sponsored=sponsored,
            )
        )
    return hits


def _is_sponsored(card: Tag) -> bool:
    label = _text(_first(card, ["span.a-color-secondary", "span.puis-label-popover-default"]))
    if "sponsored" in label.lower():
        return True
    for link in card.select("a[aria-label]"):
        if "sponsored" in (link.get("aria-label") or "").lower():
            return True
    return False


def _card_price(card: Tag) -> Tuple[str, Optional[float], str]:
    whole = _text(_first(card, ["span.a-price > span.a-offscreen", "span.a-price"]))
    if not whole:
        price_text = _text(_first(card, ["span.a-color-price", "span.a-price-whole"]))
        return parse_price(price_text)
    return parse_price(whole)


def _card_reviews(card: Tag) -> Optional[int]:
    link = _first(card, ["a[href*='#customerReviews']", "a[aria-label*='ratings']"])
    if link:
        for candidate in (link.get("aria-label") or "", _text(link)):
            value = parse_reviews(candidate)
            if value:
                return value
    counter = _first(card, ["span.a-size-base.s-underline-text", "span[aria-label$='ratings']"])
    return parse_reviews(_attr(counter, "aria-label") or _text(counter))


def has_next_page(html: str) -> bool:
    """True when the search results paginator offers a next page."""
    soup = soup_of(html)
    if soup.select_one("span.s-pagination-next.s-pagination-disabled"):
        return False
    return bool(
        soup.select_one("a.s-pagination-next")
        or soup.select_one("a[aria-label='Go to next page']")
        or soup.select_one("a.s-pagination-item[href*='page=']")
    )


# --------------------------------------------------------------------------- #
# Product detail page
# --------------------------------------------------------------------------- #
def parse_product_page(html: str, page_url: str, description_limit: int = 1200) -> ProductDetail:
    """Extract title, price, image, description and rating from a product page."""
    soup = soup_of(html)
    detail = ProductDetail()

    detail.title = _text(soup.select_one("#productTitle")) or _meta_content(
        soup, "og:title"
    ) or _text(soup.select_one("h1#title"))

    image = (
        _attr(soup.select_one("#landingImage"), "data-old-hires")
        or _attr(soup.select_one("#landingImage"), "src")
        or _attr(soup.select_one("#imgTagWrapperId img"), "src")
        or _meta_content(soup, "og:image")
    )
    detail.image_url = high_res_image(image)

    detail.price_text, detail.price_value, detail.currency = _detail_price(soup)
    detail.features = _feature_bullets(soup)
    detail.description = _description(soup, detail.features, description_limit)

    rating_text = _attr(soup.select_one("#acrPopover"), "title")
    detail.rating = parse_rating(rating_text) or parse_rating(
        _text(soup.select_one("#acrPopover"))
    )
    detail.reviews = parse_reviews(_text(soup.select_one("#acrCustomerReviewText")))

    if not detail.title:
        for block in _json_ld_blocks(soup):
            if block.get("@type") == "Product":
                detail.title = clean_text(block.get("name"))
                if not detail.image_url:
                    detail.image_url = high_res_image(str(block.get("image") or ""))
                break

    return detail


def _meta_content(soup: BeautifulSoup, prop: str) -> str:
    node = soup.select_one(f'meta[property="{prop}"], meta[name="{prop}"]')
    return _attr(node, "content")


def _detail_price(soup: BeautifulSoup) -> Tuple[str, Optional[float], str]:
    selectors = [
        "#corePriceDisplay_desktop_feature_div span.a-price span.a-offscreen",
        "#corePrice_feature_div span.a-price span.a-offscreen",
        "#corePrice_desktop span.a-price span.a-offscreen",
        "#priceblock_ourprice",
        "#priceblock_dealprice",
        "#price_inside_buybox",
        "span.a-price span.a-offscreen",
        "#tp_price_block_total_price_ww span.a-offscreen",
    ]
    for selector in selectors:
        node = soup.select_one(selector)
        if node and _text(node):
            text, value, currency = parse_price(_text(node))
            if value is not None:
                return text, value, currency
    for block in _json_ld_blocks(soup):
        offers = block.get("offers") if isinstance(block, dict) else None
        offers = offers if isinstance(offers, list) else [offers] if offers else []
        for offer in offers:
            if not isinstance(offer, dict):
                continue
            price = offer.get("price") or offer.get("lowPrice")
            if price is None:
                continue
            try:
                value = float(str(price).replace(",", ""))
            except ValueError:
                continue
            currency = str(offer.get("priceCurrency") or "")
            return f"{currency} {value:,.2f}".strip(), value, currency
    return "", None, ""


FEATURE_NOISE = (
    "see more product details",
    "make sure this fits by entering your model number",
    "›",
)


def _feature_bullets(soup: BeautifulSoup) -> List[str]:
    bullets: List[str] = []
    for item in soup.select("#feature-bullets li span.a-list-item"):
        text = clean_text(item.get_text(" ", strip=True))
        if not text or len(text) <= 3 or text in bullets:
            continue
        if text.lower() in FEATURE_NOISE:
            continue
        bullets.append(text)
    return bullets


def _description(soup: BeautifulSoup, features: List[str], limit: int) -> str:
    candidates: List[str] = []
    for selector in ("#productDescription", "#bookDescription_feature_div"):
        node = soup.select_one(selector)
        if node:
            text = clean_text(node.get_text(" ", strip=True))
            if len(text) > 40:
                candidates.append(text)
    if not candidates and features:
        candidates.append(". ".join(features))
    if not candidates:
        candidates.append(_meta_content(soup, "description"))
    if not candidates:
        candidates.append(_meta_content(soup, "og:description"))

    text = next((c for c in candidates if c), "")
    if features and text and not text.startswith(features[0]):
        text = f"{text} {' '.join(features)}"
    return truncate(text, limit)


def parse_brand(soup_or_html) -> str:
    soup = soup_or_html if isinstance(soup_or_html, BeautifulSoup) else soup_of(soup_or_html)
    byline = _text(soup.select_one("#bylineInfo"))
    if byline:
        return re.sub(r"^(Visit the|Brand:)\s*", "", byline).strip()
    return ""


def parse_availability(soup_or_html) -> str:
    soup = soup_or_html if isinstance(soup_or_html, BeautifulSoup) else soup_of(soup_or_html)
    return _text(soup.select_one("#availability"))
