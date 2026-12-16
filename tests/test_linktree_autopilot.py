from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import amazon_link  # noqa: E402
import linktree_autopilot as auto_mod  # noqa: E402
from linktree_plan import (  # noqa: E402
    LinkItem,
    build_plan,
    featured_for_date,
    load_catalog,
    load_collections,
    load_config,
    plan_fingerprint,
    short_title,
    social_items,
    validate_plan,
)
from social_captions import (  # noqa: E402
    IG_MAX_CHARS,
    daily_post,
    facebook_caption,
    instagram_caption,
)


# ---------------------------------------------------------------- amazon_link

def test_normalize_asin():
    assert amazon_link.normalize_asin("b09xs7jwhh") == "B09XS7JWHH"
    assert amazon_link.normalize_asin("B09XS7JWHH") == "B09XS7JWHH"
    assert amazon_link.normalize_asin("not-an-asin") is None
    assert amazon_link.normalize_asin("") is None
    assert amazon_link.normalize_asin(None) is None


def test_product_url_carries_tag():
    url = amazon_link.product_url(asin="B09XS7JWHH", tag="everblisslife-20")
    assert url == "https://www.amazon.com/dp/B09XS7JWHH?tag=everblisslife-20"


def test_with_tag_skips_short_links_and_foreign_urls():
    assert amazon_link.with_tag("https://amzn.to/46OrEb9", "tag-20") == "https://amzn.to/46OrEb9"
    assert amazon_link.with_tag("https://example.com/x", "tag-20") == "https://example.com/x"
    url = amazon_link.with_tag("https://www.amazon.com/dp/B00006JSUA?tag=old-20", "new-20")
    assert "tag=new-20" in url and "old-20" not in url


def test_search_url_encodes_query_and_tag():
    url = amazon_link.search_url("cozy kitchen decor", tag="everblisslife-20")
    assert url.startswith("https://www.amazon.com/s?k=cozy+kitchen+decor")
    assert "tag=everblisslife-20" in url


def test_frozen_short_links_are_never_retagged():
    """amzn.to / a.co / link.amazon carry a tag fixed at creation — never rewritten."""
    for url in ("https://amzn.to/46OrEb9", "https://a.co/d/02gSz0ZB",
                "https://link.amazon/B0bOdRosF"):
        assert amazon_link.is_frozen_short_link(url)
        assert amazon_link.with_tag(url, "mytag-20") == url
    assert not amazon_link.is_frozen_short_link("https://www.amazon.com/dp/B00006JSUA")
    assert "tag=mytag-20" in amazon_link.with_tag(
        "https://www.amazon.com/dp/B00006JSUA?tag=old-20", "mytag-20")


def test_product_url_without_tag_omits_param():
    url = amazon_link.product_url(asin="B00006JSUA", tag="")
    assert url == "https://www.amazon.com/dp/B00006JSUA"
    assert "tag" not in url


# -------------------------------------------------------------------- loaders

def test_seeded_catalog_and_collections_load():
    catalog = load_catalog(ROOT / "catalog" / "products.csv")
    assert len(catalog) == 8
    assert all(r["asin"] for r in catalog)
    collections = load_collections(ROOT / "collections.json")
    ids = [c["id"] for c in collections["collections"]]
    assert len(ids) >= 10
    assert len(ids) == len(set(ids)), "collection ids must be unique"
    config = load_config(ROOT / "config.json")
    assert config["linktree"]["handle"] == "amazonfi"
    assert config["amazon"]["tag"] == "topreview0a3e-20"
    assert set(config["social"]) == {"pinterest", "instagram", "facebook",
                                     "tiktok", "youtube"}, \
        "all five social buttons are configured (URLs may be empty until filled)"
    assert "everbliss" not in json.dumps(config), \
        "the example page's tag/socials must not leak into our config"


def test_load_catalog_skips_unpublished(tmp_path):
    csv_path = tmp_path / "products.csv"
    csv_path.write_text(
        "asin,url,title,collection,status,priority,image_url,note\n"
        "B00006JSUA,,Skillet,kitchen,publish,1,,\n"
        "B00U26V4VQ,,CATAN,games,draft,2,,\n"
        ",https://example.com/x,Not amazon,tech,publish,3,,\n"
        ",,,empty,skip,9,,\n",
        encoding="utf-8",
    )
    rows = load_catalog(csv_path)
    # unpublished row dropped; blank row dropped; direct-url row kept
    assert [r["title"] for r in rows] == ["Skillet", "Not amazon"]


# ---------------------------------------------------------------- plan builder

def _mini_world():
    collections = {
        "collections": [
            {"id": "kitchen", "title": "Cozy Kitchen Finds", "search": "cozy kitchen decor",
             "hashtags": ["kitchenfinds"]},
            {"id": "bedding", "title": "Cozy Bedding", "search": "cozy bedding",
             "hashtags": ["bedding"]},
            {"id": "tech", "title": "Home Office & Tech", "search": "home office tech",
             "hashtags": ["homeoffice"]},
        ]
    }
    catalog = [
        {"asin": "B00006JSUA", "url": "", "title": "Lodge Skillet", "collection": "kitchen",
         "status": "publish", "priority": "1", "image_url": "", "note": ""},
        {"asin": "B09XS7JWHH", "url": "", "title": "Sony Headphones", "collection": "tech",
         "status": "publish", "priority": "2", "image_url": "", "note": ""},
        {"asin": "B09HM94VDS", "url": "", "title": "Logitech Mouse", "collection": "tech",
         "status": "publish", "priority": "3", "image_url": "", "note": ""},
    ]
    config = {
        "linktree": {"handle": "everblisslifestyle", "include_social_links": True},
        "amazon": {"tag": "everblisslife-20", "marketplace": "com"},
        "social": {"instagram": "https://instagram.com/everblisslifestyle",
                   "facebook": "https://www.facebook.com/share/1HZ2mDKC5R/"},
        "schedule": {"max_products_on_linktree": 4, "featured_products_per_day": 2},
    }
    return catalog, collections, config


def test_featured_for_date_is_stable_and_rotates():
    collections = load_collections(ROOT / "collections.json")["collections"]
    day = date(2026, 12, 16)
    assert featured_for_date(collections, day) == featured_for_date(collections, day)
    assert featured_for_date(collections, day) != featured_for_date(
        collections, date.fromordinal(day.toordinal() + 1)
    )
    # full cycle returns to the same collection
    assert featured_for_date(collections, date.fromordinal(day.toordinal() + len(collections))) == \
        featured_for_date(collections, day)


def test_build_plan_order_and_budget():
    catalog, collections, config = _mini_world()
    day = date(2026, 12, 16)
    plan = build_plan(catalog, collections, config, featured_id="kitchen", day=day)

    assert plan[0].kind == "featured"
    assert plan[0].collection_id == "kitchen"
    assert "⭐" in plan[0].title
    # featured products right after the featured button, within budget
    products = [i for i in plan if i.kind == "product"]
    assert 0 < len(products) <= 4
    assert plan[1].kind == "product"
    # every collection appears exactly once
    collection_ids = [i.collection_id for i in plan if i.kind in ("featured", "collection")]
    assert sorted(collection_ids) == ["bedding", "kitchen", "tech"]
    # social links come last
    assert plan[-1].kind == "social" and plan[-2].kind == "social"
    # no duplicate urls
    urls = [i.url for i in plan]
    assert len(urls) == len(set(urls))
    # all Amazon product links are tagged
    for item in products:
        assert "tag=everblisslife-20" in item.url


def test_build_plan_max_products_respected():
    catalog, collections, config = _mini_world()
    config["schedule"]["max_products_on_linktree"] = 2
    plan = build_plan(catalog, collections, config, featured_id="tech",
                      day=date(2026, 12, 16))
    assert len([i for i in plan if i.kind == "product"]) <= 2


def test_plan_fingerprint_changes_with_url():
    day = date(2026, 12, 16)
    a = LinkItem("product", "Thing", "https://www.amazon.com/dp/B00006JSUA?tag=x")
    b = LinkItem("product", "Thing", "https://www.amazon.com/dp/B00006JSUA?tag=y")
    assert plan_fingerprint([a]) == plan_fingerprint([a])
    assert plan_fingerprint([a]) != plan_fingerprint([b])


def test_validate_plan_catches_problems():
    good = [
        LinkItem("featured", "⭐ Kitchen", "https://www.amazon.com/s?k=kitchen&tag=t", "kitchen"),
        LinkItem("product", "Skillet", "https://www.amazon.com/dp/B00006JSUA?tag=t", "kitchen"),
    ]
    assert validate_plan(good) == []
    bad = [
        LinkItem("product", "", "not-a-url"),
        LinkItem("product", "Dup", "https://www.amazon.com/dp/B00006JSUA?tag=t"),
        LinkItem("product", "Dup2", "https://www.amazon.com/dp/B00006JSUA?tag=t"),
        LinkItem("social", "Insta", "https://example.com/blog"),
    ]
    problems = validate_plan(bad)
    assert any("empty title" in p for p in problems)
    assert any("bad url" in p for p in problems)
    assert any("duplicate" in p for p in problems)
    assert validate_plan([]) == ["plan is empty"]


def test_short_title_truncates_at_word_boundary():
    assert short_title("Cozy Kitchen Finds", 40) == "Cozy Kitchen Finds"
    long = "Kitchen Storage & Organization Find For Every Cabinet"
    out = short_title(long, 40)
    assert len(out) <= 40
    assert out.endswith("…")


def test_social_items_order():
    config = {"social": {"youtube": "https://youtube.com/x", "instagram": "https://ig/x",
                         "pinterest": "https://pin/x"}}
    items = social_items(config)
    assert [i.title for i in items] == ["Pinterest", "Instagram", "YouTube"]


# ------------------------------------------------------------------ captions

def test_instagram_caption_rules():
    caption = instagram_caption(
        "Cozy Kitchen Finds",
        "everblisslifestyle",
        ["kitchenfinds", "Amazon Finds"],
        "As an Amazon Associate I earn from qualifying purchases.",
        ["Lodge Skillet", "Sony Headphones"],
    )
    assert "link in bio" in caption
    assert "#kitchenfinds" in caption
    assert "#amazonfinds" in caption  # default tag kept
    assert "As an Amazon Associate" in caption
    assert len(caption) <= IG_MAX_CHARS


def test_instagram_caption_stays_under_limit_with_many_tags():
    tags = [f"tag{i}" for i in range(60)]
    caption = instagram_caption("A Very Long Featured Collection Title Here", "h", tags,
                                "Disclosure.", ["p1", "p2", "p3", "p4", "p5"])
    assert len(caption) <= IG_MAX_CHARS
    assert caption.count("#") <= 30


def test_facebook_caption_contains_linktree_url():
    caption = facebook_caption(
        "Christmas Finds",
        "https://linktr.ee/everblisslifestyle",
        "As an Amazon Associate I earn from qualifying purchases.",
        ["CATAN"],
    )
    assert "https://linktr.ee/everblisslifestyle" in caption
    assert "As an Amazon Associate" in caption
    assert "Christmas Finds" in caption


def test_daily_post_shape():
    catalog, collections, config = _mini_world()
    day = date(2026, 12, 16)
    plan = build_plan(catalog, collections, config, featured_id="kitchen", day=day)
    post = daily_post(plan, config, collections, day, "https://linktr.ee/everblisslifestyle")
    assert post["date"] == "2026-12-16"
    assert post["featured_collection"] == "kitchen"
    assert post["linktree_url"] == "https://linktr.ee/everblisslifestyle"
    assert "link in bio" in post["instagram"]
    assert "https://linktr.ee/everblisslifestyle" in post["facebook"]
    assert len(post["hashtags"]) <= 30


# -------------------------------------------------------------- state & gate

def test_state_gate_skips_only_completed_auto_runs():
    today = date(2026, 12, 16)
    done = {"last_completed_date": "2026-12-16", "featured_collection": "kitchen"}
    assert auto_mod.state_gate(done, today, "auto", force=False)[0] is True
    assert auto_mod.state_gate(done, today, "auto", force=True)[0] is False
    assert auto_mod.state_gate(done, today, "rehearsal", force=False)[0] is False
    assert auto_mod.state_gate(done, today, "plan", force=False)[0] is False
    empty = {"last_completed_date": ""}
    assert auto_mod.state_gate(empty, today, "auto", force=False)[0] is False
    assert auto_mod.state_gate(done, date(2026, 12, 17), "auto", force=False)[0] is False


def test_env_overrides_beat_config(monkeypatch):
    monkeypatch.setenv("AMAZON_AFFILIATE_TAG", "envtag-20")
    monkeypatch.setenv("LINKTREE_HANDLE", "otherhandle")
    config = {"amazon": {"tag": "filetag-20"}, "linktree": {"handle": "filehandle"}}
    out = auto_mod.apply_env_overrides(config)
    assert out["amazon"]["tag"] == "envtag-20"
    assert out["linktree"]["handle"] == "otherhandle"


def test_auto_refuses_without_associates_tag(monkeypatch, tmp_path, capsys):
    """No tag -> auto mode exits 3 before touching anything (commissions!)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LINKTREE_EMAIL", "owner@example.com")
    monkeypatch.setenv("LINKTREE_PASSWORD", "secret")
    monkeypatch.delenv("AMAZON_AFFILIATE_TAG", raising=False)
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    cfg["amazon"]["tag"] = ""  # simulate an unfilled Associates tag
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    rc = auto_mod.main([
        "--mode", "auto", "--config", str(cfg_path),
        "--collections", str(ROOT / "collections.json"),
        "--catalog", str(ROOT / "catalog" / "products.csv"),
        "--date", "2026-12-16",
    ])
    assert rc == 3
    assert "Associates tag" in capsys.readouterr().out


def test_seeded_repo_end_to_end_rehearsal(capsys):
    """Full plan + captions from the real committed files must validate clean."""
    config = load_config(ROOT / "config.json")
    collections = load_collections(ROOT / "collections.json")
    catalog = load_catalog(ROOT / "catalog" / "products.csv")
    day = date(2026, 12, 16)
    featured = featured_for_date(collections["collections"], day)
    plan = build_plan(catalog, collections, config, featured_id=featured, day=day)
    assert validate_plan(plan) == []
    assert len([i for i in plan if i.kind == "product"]) <= \
        config["schedule"]["max_products_on_linktree"]
    post = daily_post(plan, config, collections, day,
                      auto_mod.linktree_url(config))
    assert post["instagram"] and post["facebook"]
