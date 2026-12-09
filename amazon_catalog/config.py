"""Configuration loading and validation.

Values are resolved in this order (highest priority first):

1. Command-line flags (``--zip``, ``--products-per-category``, ...)
2. YAML config file (``config.yaml`` next to the project, or ``--config``)
3. Built-in defaults

Environment variables are intentionally *not* used for the affiliate tag so
that secrets are never baked into the repository by accident.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

import yaml

DEFAULT_CONFIG_PATH = "config.yaml"
TEMPLATE_CONFIG_PATH = "config/config.example.yaml"
DEFAULT_MARKETPLACE = "www.amazon.com"
DEFAULT_CURRENCY = "USD"

DOMAIN_RE = re.compile(r"^[a-z0-9.-]+\.amazon\.[a-z.]+$", re.IGNORECASE)
TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,79}$")

# Tags shipped in the template. Treated as "not filled in yet" so a run can never
# silently produce affiliate links that don't track.
PLACEHOLDER_TAGS = {
    "CHANGE-ME-20",
    "CHANGEME-20",
    "YOURTAG-20",
    "YOUR-TAG-20",
}


class ConfigError(ValueError):
    """Raised when user configuration is invalid."""


@dataclass
class CategoryConfig:
    """One category to scrape.

    * ``keyword`` – search term used on the marketplace (e.g. ``"wireless earbuds"``).
    * ``url``     – optional explicit search/category URL; overrides ``keyword``.
    * ``id``      – optional Amazon browse-node id (used to build ``/s?rh=n:<id>``).
    """

    name: str
    keyword: str = ""
    url: str = ""
    id: str = ""

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")

    def validate(self) -> None:
        if not self.name.strip():
            raise ConfigError("Every category needs a non-empty name.")
        if not (self.keyword.strip() or self.url.strip() or self.id.strip()):
            raise ConfigError(
                f"Category '{self.name}' needs one of: keyword, url, or id."
            )
        if self.url and not self.url.lower().startswith("https://"):
            raise ConfigError(f"Category '{self.name}': url must start with https://")
        if self.id and not self.id.isdigit():
            raise ConfigError(f"Category '{self.name}': id must be numeric.")


@dataclass
class ScriptConfig:
    """Fully resolved configuration for one run."""

    zip_code: str = "10001"
    affiliate_tag: str = ""
    marketplace: str = DEFAULT_MARKETPLACE
    currency: str = DEFAULT_CURRENCY
    products_per_category: int = 50
    max_pages_per_category: int = 8
    detail_concurrency: int = 4
    request_delay: float = 1.2
    timeout: float = 25.0
    retries: int = 3
    engine: str = "requests"  # requests | browser | auto
    fetch_descriptions: bool = True
    description_limit: int = 1200
    include_sponsored: bool = False
    sort: str = "featured"
    categories: List[CategoryConfig] = field(default_factory=list)
    user_agent: str = ""
    proxy_url: str = ""
    cookies_file: str = ""
    output_path: str = ""
    state_path: str = ""

    def validate(self) -> None:
        if not re.fullmatch(r"\d{5}", str(self.zip_code)):
            raise ConfigError(f"zip must be a 5-digit US ZIP code, got {self.zip_code!r}.")
        if not DOMAIN_RE.match(self.marketplace):
            raise ConfigError(
                f"marketplace must look like 'www.amazon.com', got {self.marketplace!r}."
            )
        if not 1 <= self.products_per_category <= 500:
            raise ConfigError("products_per_category must be between 1 and 500.")
        if not 1 <= self.max_pages_per_category <= 50:
            raise ConfigError("max_pages_per_category must be between 1 and 50.")
        if not 1 <= self.detail_concurrency <= 16:
            raise ConfigError("detail_concurrency must be between 1 and 16.")
        if self.request_delay < 0:
            raise ConfigError("request_delay cannot be negative.")
        if self.engine not in {"requests", "browser", "auto"}:
            raise ConfigError("engine must be one of: requests, browser, auto.")
        if not self.categories:
            raise ConfigError(
                "No categories configured. Copy config/config.example.yaml to "
                "config.yaml or pass --config."
            )
        seen = set()
        for category in self.categories:
            category.validate()
            if category.name.lower() in seen:
                raise ConfigError(f"Duplicate category name: {category.name!r}.")
            seen.add(category.name.lower())
        if not self.affiliate_tag:
            raise ConfigError(
                "affiliate_tag is required (your Amazon Associates tag, e.g. "
                "'mytag-20'). Pass --tag or set affiliate_tag in config.yaml."
            )
        if not TAG_RE.match(self.affiliate_tag):
            raise ConfigError(
                f"affiliate_tag {self.affiliate_tag!r} looks invalid; expected "
                "letters/digits/hyphens like 'mytag-20'."
            )
        if self.affiliate_tag in PLACEHOLDER_TAGS:
            raise ConfigError(
                f"affiliate_tag is still the placeholder {self.affiliate_tag!r}. "
                "Open config.yaml and replace it with your real Amazon Associates "
                "tag (e.g. 'mytag-20'), then run again."
            )


def _read_yaml(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
    except OSError as exc:
        raise ConfigError(f"Could not read config file {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Config file {path} must contain a YAML mapping.")
    return data


def _parse_categories(raw: Iterable[Any]) -> List[CategoryConfig]:
    categories: List[CategoryConfig] = []
    for item in raw:
        if isinstance(item, str):
            categories.append(CategoryConfig(name=item, keyword=item))
            continue
        if not isinstance(item, dict):
            raise ConfigError(f"Category entries must be strings or mappings, got {item!r}.")
        unknown = set(item) - {"name", "keyword", "url", "id"}
        if unknown:
            raise ConfigError(
                f"Category {item.get('name', '<unnamed>')}: unknown keys {sorted(unknown)}."
            )
        name = str(item.get("name") or item.get("keyword") or "").strip()
        categories.append(
            CategoryConfig(
                name=name,
                keyword=str(item.get("keyword") or "").strip(),
                url=str(item.get("url") or "").strip(),
                id=str(item.get("id") or "").strip(),
            )
        )
    return categories


def load_config(
    path: Optional[str] = None,
    overrides: Optional[Dict[str, Any]] = None,
) -> ScriptConfig:
    """Load YAML config, apply *overrides* (non-None values), validate."""
    path = path or (DEFAULT_CONFIG_PATH if os.path.exists(DEFAULT_CONFIG_PATH) else None)
    data: Dict[str, Any] = _read_yaml(path) if path else {}
    data.update({key: value for key, value in (overrides or {}).items() if value is not None})

    raw_categories = data.pop("categories", [])
    known = {f.name for f in ScriptConfig.__dataclass_fields__.values()}  # type: ignore[attr-defined]
    unknown = set(data) - known
    if unknown:
        raise ConfigError(f"Unknown config keys: {sorted(unknown)}")

    if "products_per_category" in data:
        try:
            data["products_per_category"] = int(data["products_per_category"])
        except (TypeError, ValueError) as exc:
            raise ConfigError("products_per_category must be an integer.") from exc
    for key in ("max_pages_per_category", "detail_concurrency", "retries"):
        if key in data:
            try:
                data[key] = int(data[key])
            except (TypeError, ValueError) as exc:
                raise ConfigError(f"{key} must be an integer.") from exc
    for key in ("request_delay", "timeout"):
        if key in data:
            try:
                data[key] = float(data[key])
            except (TypeError, ValueError) as exc:
                raise ConfigError(f"{key} must be a number.") from exc
    data["zip_code"] = str(data.get("zip_code", "10001")).strip()
    data["affiliate_tag"] = str(data.get("affiliate_tag", "")).strip()
    data["marketplace"] = str(data.get("marketplace", DEFAULT_MARKETPLACE)).strip().lower()

    config = ScriptConfig(**data)
    config.categories = _parse_categories(raw_categories)
    config.validate()
    return config
