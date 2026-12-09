"""Crawler tests using a fake fetcher (no network)."""

from __future__ import annotations

import os

from amazon_catalog.config import CategoryConfig, ScriptConfig
from amazon_catalog.crawler import CatalogCrawler
from amazon_catalog.net import BlockedError, FetchResult

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def read(name: str) -> str:
    with open(os.path.join(FIXTURES, name), "r", encoding="utf-8") as handle:
        return handle.read()


class FakeFetcher:
    """Mimics the HttpFetcher surface the crawler depends on."""

    def __init__(self, search_html: str, product_html: str, block_after: int = 10 ** 6):
        self.base_url = "https://www.amazon.com"
        self.search_html = search_html
        self.product_html = product_html
        self.block_after = block_after
        self.calls = []
        self.zip_confirmed = True
        self.zip_message = "confirmed"
        self.primed = False

    def prime(self):
        self.primed = True

    def get(self, url, **_kwargs):
        self.calls.append(url)
        if len(self.calls) > self.block_after:
            raise BlockedError("simulated bot wall")
        if "/s?" in url:
            return FetchResult(200, self.search_html, url)
        return FetchResult(200, self.product_html, url)

    def close(self):
        pass


def make_config(**overrides) -> ScriptConfig:
    config = ScriptConfig(
        affiliate_tag="mytag-20",
        products_per_category=2,
        request_delay=0,
        detail_concurrency=1,
        max_pages_per_category=3,
        categories=[CategoryConfig(name="Electronics", keyword="electronics")],
        **overrides,
    )
    config.validate()
    return config


def run_crawler(fetcher, config=None):
    import logging

    config = config or make_config()
    crawler = CatalogCrawler(config, fetcher, logging.getLogger("test"))
    return crawler.run()


def test_collects_products_with_descriptions():
    fetcher = FakeFetcher(read("search_page.html"), read("product_page.html"))
    result = run_crawler(fetcher)

    assert len(result.products) == 2
    product = result.products[0]
    assert product.asin == "B0C1234ABC"
    assert product.affiliate_url.startswith("https://www.amazon.com/dp/B0C1234ABC?tag=mytag-20")
    assert "30 hours of playback" in product.description
    assert product.price_value == 39.99
    assert product.rank == 1


def test_detail_requests_use_fetcher_base_url():
    """A mock/proxy base must apply to product pages too, not only search."""
    fetcher = FakeFetcher(read("search_page.html"), read("product_page.html"))
    fetcher.base_url = "http://127.0.0.1:9"
    fetcher.detail_base_url = "http://127.0.0.1:9"
    config = make_config()
    crawler = CatalogCrawler(config, fetcher, __import__("logging").getLogger("test"))
    crawler.run()
    detail_calls = [url for url in fetcher.calls if "/dp/" in url]
    assert detail_calls == [
        "http://127.0.0.1:9/dp/B0C1234ABC?language=en_US",
        "http://127.0.0.1:9/dp/B0E5555AAA?language=en_US",
    ]


def test_skips_description_requests_when_disabled():
    fetcher = FakeFetcher(read("search_page.html"), read("product_page.html"))
    config = make_config(fetch_descriptions=False)
    result = run_crawler(fetcher, config)
    assert len(result.products) == 2
    assert all("/dp/" not in url for url in fetcher.calls)
    assert result.products[0].description == ""


def test_blocked_mid_run_keeps_partial_rows():
    fetcher = FakeFetcher(read("search_page.html"), read("product_page.html"), block_after=2)
    result = run_crawler(fetcher)
    # search page + first detail page succeed, then the wall appears
    assert result.categories[0].status == "blocked"
    assert len(result.products) == 2  # rows survive with search-page data
    assert result.blocked is True


def test_zero_products_marks_partial():
    empty = "<html><body>No results</body></html>"
    fetcher = FakeFetcher(empty, empty)
    result = run_crawler(fetcher)
    assert result.products == []
    assert result.categories[0].status == "partial"


def test_checkpoint_roundtrip(tmp_path):
    fetcher = FakeFetcher(read("search_page.html"), read("product_page.html"))
    result = run_crawler(fetcher)
    path = str(tmp_path / "state.json")
    CatalogCrawler.save_checkpoint(result, path)
    loaded = CatalogCrawler.load_checkpoint(path)
    assert loaded is not None
    assert loaded.total_products == result.total_products
    assert loaded.products[0].asin == result.products[0].asin
    assert loaded.categories[0].name == "Electronics"


def test_resume_skips_completed_categories():
    fetcher = FakeFetcher(read("search_page.html"), read("product_page.html"))
    config = make_config(fetch_descriptions=False)
    config.categories.append(CategoryConfig(name="Books", keyword="books"))
    first = run_crawler(fetcher, config)
    assert len(first.categories) == 2

    crawler = CatalogCrawler(config, fetcher, __import__("logging").getLogger("test"))
    resumed = crawler.run(partial=first)
    assert len(resumed.products) == first.total_products  # nothing re-scraped / duplicated
    assert len(resumed.categories) == 2
