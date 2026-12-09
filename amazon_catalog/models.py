"""Domain models shared by the scraper, exporter and CLI."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import List, Optional

from .utils import utc_now_iso


@dataclass
class Product:
    """One catalog row."""

    category: str
    asin: str
    title: str
    description: str = ""
    price_text: str = ""
    price_value: Optional[float] = None
    currency: str = ""
    image_url: str = ""
    product_url: str = ""
    affiliate_url: str = ""
    rating: Optional[float] = None
    reviews: Optional[int] = None
    rank: int = 0
    scraped_at: str = field(default_factory=utc_now_iso)


@dataclass
class CategoryStats:
    """Per-category progress/result information."""

    name: str
    target: int
    collected: int = 0
    pages_fetched: int = 0
    duplicates: int = 0
    detail_failures: int = 0
    status: str = "pending"  # completed | partial | error | blocked
    message: str = ""


@dataclass
class CatalogResult:
    """Everything produced by one scraping run."""

    products: List[Product] = field(default_factory=list)
    categories: List[CategoryStats] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    started_at: str = field(default_factory=utc_now_iso)
    finished_at: str = ""
    engine: str = "requests"

    @property
    def total_products(self) -> int:
        return len(self.products)

    @property
    def blocked(self) -> bool:
        return any(c.status == "blocked" for c in self.categories)

    def snapshot(self) -> "CatalogResult":
        """Deep copy suitable for checkpointing / partial exports."""
        return CatalogResult(
            products=copy.deepcopy(self.products),
            categories=copy.deepcopy(self.categories),
            warnings=list(self.warnings),
            started_at=self.started_at,
            finished_at=self.finished_at,
            engine=self.engine,
        )
