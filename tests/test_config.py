"""Configuration loading and validation tests."""

from __future__ import annotations

import pytest

from amazon_catalog.config import ConfigError, load_config

BASE_CATEGORIES = [{"name": "Electronics", "keyword": "electronics"}]


def write_config(tmp_path, **overrides):
    import yaml

    data = {
        "affiliate_tag": "mytag-20",
        "zip_code": "10001",
        "products_per_category": 50,
        "categories": BASE_CATEGORIES,
    }
    data.update(overrides)
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return str(path)


def test_loads_valid_config(tmp_path):
    config = load_config(write_config(tmp_path))
    assert config.zip_code == "10001"
    assert config.products_per_category == 50
    assert config.categories[0].name == "Electronics"
    assert config.marketplace == "www.amazon.com"


def test_overrides_beat_file(tmp_path):
    config = load_config(write_config(tmp_path), {"zip_code": "90210", "products_per_category": 10})
    assert config.zip_code == "90210"
    assert config.products_per_category == 10


def test_rejects_bad_zip(tmp_path):
    with pytest.raises(ConfigError, match="5-digit"):
        load_config(write_config(tmp_path, zip_code="1001"))


def test_requires_affiliate_tag(tmp_path):
    with pytest.raises(ConfigError, match="affiliate_tag"):
        load_config(write_config(tmp_path, affiliate_tag=""))


def test_rejects_unedited_placeholder_tag(tmp_path):
    """The shipped template tag must never produce silently broken links."""
    with pytest.raises(ConfigError, match="still the placeholder"):
        load_config(write_config(tmp_path, affiliate_tag="CHANGE-ME-20"))


def test_demo_tag_is_allowed(tmp_path):
    config = load_config(write_config(tmp_path, affiliate_tag="demo-20"))
    assert config.affiliate_tag == "demo-20"


def test_rejects_bad_tag(tmp_path):
    with pytest.raises(ConfigError, match="looks invalid"):
        load_config(write_config(tmp_path, affiliate_tag="tag with spaces!"))


def test_rejects_unknown_key(tmp_path):
    with pytest.raises(ConfigError, match="Unknown config keys"):
        load_config(write_config(tmp_path, typo_key=1))


def test_rejects_empty_categories(tmp_path):
    with pytest.raises(ConfigError, match="No categories"):
        load_config(write_config(tmp_path, categories=[]))


def test_rejects_duplicate_categories(tmp_path):
    with pytest.raises(ConfigError, match="Duplicate"):
        load_config(write_config(tmp_path, categories=BASE_CATEGORIES * 2))


def test_string_category_becomes_keyword(tmp_path):
    config = load_config(write_config(tmp_path, categories=["Pet Supplies"]))
    assert config.categories[0].keyword == "Pet Supplies"
    assert config.categories[0].slug == "pet-supplies"


def test_rejects_category_without_target(tmp_path):
    with pytest.raises(ConfigError, match="needs one of"):
        load_config(write_config(tmp_path, categories=[{"name": "Empty"}]))


def test_rejects_non_https_url(tmp_path):
    with pytest.raises(ConfigError, match="https://"):
        load_config(
            write_config(tmp_path, categories=[{"name": "X", "url": "http://amazon.com/s?k=x"}])
        )


def test_products_per_category_bounds(tmp_path):
    with pytest.raises(ConfigError, match="between 1 and 500"):
        load_config(write_config(tmp_path, products_per_category=0))


def test_bad_engine(tmp_path):
    with pytest.raises(ConfigError, match="engine"):
        load_config(write_config(tmp_path, engine="selenium"))
