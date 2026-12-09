"""Offline tests for the HTML parsers (no network required)."""

from __future__ import annotations

import os

import pytest

from amazon_catalog.parsing import (
    build_affiliate_url,
    extract_asin,
    high_res_image,
    parse_price,
    parse_product_page,
    parse_search_page,
    has_next_page,
)

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def read(name: str) -> str:
    with open(os.path.join(FIXTURES, name), "r", encoding="utf-8") as handle:
        return handle.read()


# --------------------------------------------------------------------------- #
# Price parsing
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "raw, value, currency",
    [
        ("$39.99", 39.99, "USD"),
        ("$1,299.00", 1299.0, "USD"),
        ("£25.50", 25.5, "GBP"),
        ("€18", 18.0, "EUR"),
        ("US$12.34", 12.34, "USD"),
        ("", None, ""),
        ("See price in cart", None, ""),
    ],
)
def test_parse_price(raw, value, currency):
    _text, parsed, code = parse_price(raw)
    assert parsed == value
    if value is not None:
        assert code == currency


# --------------------------------------------------------------------------- #
# ASIN / URL helpers
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "url, asin",
    [
        ("https://www.amazon.com/dp/B0C1234ABC", "B0C1234ABC"),
        ("https://www.amazon.com/Some-Title/dp/B0D9876XYZ/ref=sr_1_2", "B0D9876XYZ"),
        ("https://www.amazon.com/gp/product/B0E5555AAA?th=1", "B0E5555AAA"),
        ("https://www.amazon.com/s?k=earbuds&asin=B0C1234ABC", "B0C1234ABC"),
        ("https://www.amazon.com/s?k=earbuds", ""),
    ],
)
def test_extract_asin(url, asin):
    assert extract_asin(url) == asin


def test_build_affiliate_url():
    url = build_affiliate_url("B0C1234ABC", "www.amazon.com", "mytag-20")
    assert url.startswith("https://www.amazon.com/dp/B0C1234ABC?")
    assert "tag=mytag-20" in url
    # The tag must be URL-encoded if it contains unusual characters.
    assert "tag=my%20tag-20" not in url


def test_high_res_image_strips_modifiers():
    assert (
        high_res_image("https://m.media-amazon.com/images/I/71abc123._AC_UL320_.jpg")
        == "https://m.media-amazon.com/images/I/71abc123.jpg"
    )
    assert high_res_image("") == ""


# --------------------------------------------------------------------------- #
# Search page
# --------------------------------------------------------------------------- #
def test_parse_search_page_skips_sponsored_and_duplicates():
    hits = parse_search_page(read("search_page.html"), "https://www.amazon.com", include_sponsored=False)
    asins = [hit.asin for hit in hits]
    assert asins == ["B0C1234ABC", "B0E5555AAA"]


def test_parse_search_page_fields():
    hits = parse_search_page(read("search_page.html"), "https://www.amazon.com")
    first = hits[0]
    assert first.title.startswith("SoundCore Wireless Earbuds")
    assert first.price_value == 39.99
    assert first.currency == "USD"
    assert first.image_url == "https://m.media-amazon.com/images/I/71abc123.jpg"
    assert "B0C1234ABC" in first.url
    assert first.rating == 4.5
    assert first.reviews == 1234


def test_parse_search_page_includes_sponsored_when_asked():
    hits = parse_search_page(read("search_page.html"), "https://www.amazon.com", include_sponsored=True)
    assert "B0D9876XYZ" in [hit.asin for hit in hits]


def test_has_next_page_detects_disabled_paginator():
    assert has_next_page(read("search_page.html")) is False
    html = read("search_page.html").replace(" s-pagination-disabled", "")
    html = html.replace('<span class="s-pagination-item s-pagination-next"', '<a class="s-pagination-next"')
    assert has_next_page(html) is True


# --------------------------------------------------------------------------- #
# Product page
# --------------------------------------------------------------------------- #
def test_parse_product_page():
    detail = parse_product_page(read("product_page.html"), "https://www.amazon.com/dp/B0C1234ABC")
    assert detail.title == "SoundCore Wireless Earbuds with Charging Case, Bluetooth 5.3"
    assert detail.price_value == 39.99
    assert detail.currency == "USD"
    assert detail.image_url == "https://m.media-amazon.com/images/I/71abc123.jpg"
    assert detail.rating == 4.5
    assert detail.reviews == 1234
    assert "30 hours of playback" in detail.description
    assert "See more product details" not in detail.description


def test_description_limit_is_respected():
    detail = parse_product_page(
        read("product_page.html"), "https://www.amazon.com/dp/B0C1234ABC", description_limit=60
    )
    assert len(detail.description) <= 61  # +1 for the ellipsis
