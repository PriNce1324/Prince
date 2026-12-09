"""Crawl orchestration: search pages -> product pages -> Product objects."""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Dict, List, Optional
from urllib.parse import quote

from .config import CategoryConfig, ScriptConfig
from .models import CatalogResult, CategoryStats, Product
from .net import BlockedError, FetchError, HttpFetcher
from .parsing import (
    SearchHit,
    build_affiliate_url,
    canonical_product_url,
    parse_product_page,
    parse_search_page,
)
from .utils import utc_now_iso

SORT_PARAMS = {
    "featured": "",
    "price-asc": "price-asc-rank",
    "price-desc": "price-desc-rank",
    "rating": "review-rank",
    "newest": "date-desc-rank",
}


class CatalogCrawler:
    """Runs one catalog build end to end."""

    def __init__(self, config: ScriptConfig, fetcher: HttpFetcher, logger):
        self.config = config
        self.fetcher = fetcher
        self.log = logger

    # -- public API -----------------------------------------------------------
    def run(
        self,
        categories: Optional[List[CategoryConfig]] = None,
        on_progress: Optional[Callable[[CatalogResult], None]] = None,
        partial: Optional[CatalogResult] = None,
    ) -> CatalogResult:
        categories = categories or self.config.categories
        result = partial if partial is not None else CatalogResult()
        result.engine = self.config.engine
        done = {stats.name for stats in result.categories if stats.status == "completed"}
        if done:
            categories = [c for c in categories if c.name not in done]
            self.log.info("Skipping %d already-completed categories.", len(done))

        self.log.info("Building catalog for ZIP %s on %s", self.config.zip_code, self.config.marketplace)
        try:
            self.fetcher.prime()
        except BlockedError as exc:
            message = (
                "Amazon served a bot wall before scraping started. Try again later, "
                "use --delay 3, or run with --engine browser."
            )
            self.log.error("%s (%s)", message, exc)
            for category in categories:
                result.categories.append(
                    CategoryStats(category.name, self.config.products_per_category, status="blocked", message=message)
                )
            result.warnings.append(message)
            result.finished_at = utc_now_iso()
            return result

        try:
            for index, category in enumerate(categories, start=1):
                self.log.info(
                    "[%d/%d] %s (target: %d products)",
                    index, len(categories), category.name, self.config.products_per_category,
                )
                stats = self.scrape_category(category, result.products)
                result.categories.append(stats)
                self.log.info(
                    "  -> %d/%d products, %d pages, status=%s",
                    stats.collected, stats.target, stats.pages_fetched, stats.status,
                )
                if on_progress:
                    on_progress(result.snapshot())
                if stats.status == "blocked":
                    result.warnings.append(
                        f"Scraping stopped at '{category.name}': Amazon started blocking requests."
                    )
                    break
        finally:
            result.finished_at = utc_now_iso()
        return result

    # -- category scraping ----------------------------------------------------
    def scrape_category(self, category: CategoryConfig, sink: List[Product]) -> CategoryStats:
        target = self.config.products_per_category
        stats = CategoryStats(name=category.name, target=target, status="completed")
        hits: List[SearchHit] = []
        seen_asins: set = set()
        page = 1

        while len(hits) < target and page <= self.config.max_pages_per_category:
            url = self._page_url(category, page)
            try:
                response = self.fetcher.get(url)
            except BlockedError:
                stats.status = "blocked"
                stats.message = "Amazon bot wall while reading search results"
                break
            except FetchError as exc:
                self.log.warning("  search page %d failed: %s", page, exc)
                stats.message = f"search page {page} failed"
                page += 1
                continue

            stats.pages_fetched += 1
            page_hits = parse_search_page(
                response.text, self.fetcher.base_url, self.config.include_sponsored
            )
            if not page_hits:
                self.log.info("  page %d returned no products; stopping pagination.", page)
                break

            new_hits = 0
            for hit in page_hits:
                if hit.asin in seen_asins:
                    stats.duplicates += 1
                    continue
                seen_asins.add(hit.asin)
                hits.append(hit)
                new_hits += 1
                if len(hits) >= target:
                    break
            self.log.info("  page %d: +%d new (total %d)", page, new_hits, len(hits))
            if new_hits == 0:
                break
            page += 1

        hits = hits[:target]
        if hits:
            products = self._enrich(category, hits, stats)
            sink.extend(products)
        stats.collected = len([p for p in sink if p.category == category.name])

        if stats.status != "blocked" and stats.collected < target:
            stats.status = "partial"
            if not stats.message:
                stats.message = (
                    f"only {stats.collected} of {target} products were available "
                    f"in {stats.pages_fetched} pages"
                )
        return stats

    def _page_url(self, category: CategoryConfig, page: int) -> str:
        if category.url:
            base = category.url
            separator = "&" if "?" in base else "?"
            return f"{base}{separator}page={page}&language=en_US"
        if category.id:
            return (
                f"{self.fetcher.base_url}/s?rh=n%3A{category.id}&page={page}"
                f"&language=en_US"
            )
        sort = SORT_PARAMS.get(self.config.sort, "")
        params = f"k={quote(category.keyword)}&page={page}&language=en_US"
        if sort:
            params += f"&s={sort}"
        return f"{self.fetcher.base_url}/s?{params}"

    def _detail_url(self, asin: str) -> str:
        """Product-page URL; honours a fetcher base override (mock server, proxy)."""
        base = getattr(self.fetcher, "detail_base_url", None) or self.fetcher.base_url.rstrip("/")
        return f"{base}/dp/{asin}?language=en_US"

    # -- detail enrichment ----------------------------------------------------
    def _enrich(self, category: CategoryConfig, hits: List[SearchHit], stats: CategoryStats) -> List[Product]:
        rank_by_asin: Dict[str, int] = {hit.asin: index for index, hit in enumerate(hits, start=1)}
        products: Dict[str, Product] = {}

        def base_product(hit: SearchHit) -> Product:
            return Product(
                category=category.name,
                asin=hit.asin,
                title=hit.title,
                description="",
                price_text=hit.price_text,
                price_value=hit.price_value,
                currency=hit.currency or self.config.currency,
                image_url=hit.image_url,
                product_url=canonical_product_url(hit.asin, self.config.marketplace),
                affiliate_url=build_affiliate_url(
                    hit.asin, self.config.marketplace, self.config.affiliate_tag
                ),
                rating=hit.rating,
                reviews=hit.reviews,
                rank=rank_by_asin[hit.asin],
            )

        if not self.config.fetch_descriptions:
            for hit in hits:
                products[hit.asin] = base_product(hit)
            return list(products.values())

        def fetch_detail(hit: SearchHit) -> Optional[Product]:
            product = base_product(hit)
            url = self._detail_url(hit.asin)
            try:
                response = self.fetcher.get(url)
            except BlockedError:
                raise
            except FetchError as exc:
                self.log.debug("detail %s failed: %s", hit.asin, exc)
                return product
            detail = parse_product_page(
                response.text, response.url, self.config.description_limit
            )
            product.title = detail.title or product.title
            product.description = detail.description
            product.image_url = detail.image_url or product.image_url
            if detail.price_value is not None and product.price_value is None:
                product.price_text = detail.price_text or product.price_text
                product.price_value = detail.price_value
                product.currency = detail.currency or product.currency
            product.rating = detail.rating or product.rating
            product.reviews = detail.reviews if detail.reviews is not None else product.reviews
            return product

        if self.config.detail_concurrency <= 1:
            for hit in hits:
                try:
                    products[hit.asin] = fetch_detail(hit) or base_product(hit)
                except BlockedError:
                    stats.status = "blocked"
                    stats.message = "bot wall while reading product details"
                    products[hit.asin] = base_product(hit)
                    for remaining in hits:
                        products.setdefault(remaining.asin, base_product(remaining))
                    break
                except Exception as exc:  # noqa: BLE001 - keep the row usable
                    self.log.debug("detail %s crashed: %s", hit.asin, exc)
                    stats.detail_failures += 1
                    products[hit.asin] = base_product(hit)
            return [products[hit.asin] for hit in hits if hit.asin in products]

        batch_size = max(self.config.detail_concurrency * 3, 6)
        blocked = False
        for start in range(0, len(hits), batch_size):
            batch = hits[start : start + batch_size]
            with ThreadPoolExecutor(max_workers=self.config.detail_concurrency) as pool:
                futures = {pool.submit(fetch_detail, hit): hit for hit in batch}
                for future in as_completed(futures):
                    hit = futures[future]
                    try:
                        product = future.result()
                    except BlockedError:
                        blocked = True
                        product = base_product(hit)
                    except Exception as exc:  # noqa: BLE001 - keep the row usable
                        self.log.debug("detail %s crashed: %s", hit.asin, exc)
                        stats.detail_failures += 1
                        product = base_product(hit)
                    if product is None:
                        stats.detail_failures += 1
                        product = base_product(hit)
                    products[hit.asin] = product
            if blocked:
                stats.status = "blocked"
                stats.message = "bot wall while reading product details"
                for hit in hits[start + batch_size :]:
                    products[hit.asin] = base_product(hit)
                break
        return [products[hit.asin] for hit in hits if hit.asin in products]

    # -- checkpointing --------------------------------------------------------
    @staticmethod
    def checkpoint_path(config: ScriptConfig, output_path: str) -> str:
        return config.state_path or f"{output_path}.state.json"

    @staticmethod
    def save_checkpoint(result: CatalogResult, path: str) -> None:
        """Persist scraped rows so an interrupted run can be exported/resumed."""
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        payload = {
            "started_at": result.started_at,
            "finished_at": result.finished_at,
            "engine": result.engine,
            "warnings": result.warnings,
            "products": [product.__dict__ for product in result.products],
            "categories": [stats.__dict__ for stats in result.categories],
        }
        temp = f"{path}.tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=1)
        os.replace(temp, path)

    @staticmethod
    def load_checkpoint(path: str) -> Optional[CatalogResult]:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError):
            return None
        result = CatalogResult(
            started_at=payload.get("started_at", ""),
            finished_at=payload.get("finished_at", ""),
            engine=payload.get("engine", "requests"),
            warnings=list(payload.get("warnings", [])),
        )
        result.products = [Product(**row) for row in payload.get("products", [])]
        result.categories = [CategoryStats(**row) for row in payload.get("categories", [])]
        return result
