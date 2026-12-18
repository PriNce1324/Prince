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

import amazon_import  # noqa: E402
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

def test_seeded_repo_config_and_catalog_load():
    catalog = load_catalog(ROOT / "catalog" / "products.csv")
    # 8 manual rows + auto-imported Best Sellers rows (96 landed via the
    # chore(catalog) commit on 2026-12-16) — the manual ones must survive.
    assert len(catalog) >= 8
    assert all(r["asin"] for r in catalog)
    manual = {r["asin"] for r in catalog} & {
        "B00006JSUA", "B09XS7JWHH", "B09HM94VDS"}  # spot-check manual rows
    assert manual, "manual catalog rows disappeared"
    collections = load_collections(ROOT / "collections.json")
    ids = [c["id"] for c in collections["collections"]]
    assert len(ids) >= 10
    assert len(ids) == len(set(ids)), "collection ids must be unique"
    config = load_config(ROOT / "config.json")
    assert config["linktree"]["handle"] == "amazonfi"
    assert config["amazon"]["tag"] == "topreview0a3e-20"
    assert set(config["social"]) == {"pinterest", "instagram", "facebook",
                                     "tiktok", "youtube"}
    # Linktree-only: publishing config must be gone
    assert "meta" not in config and "disclosure" not in config
    assert "everbliss" not in json.dumps(config), \
        "the example page's tag/socials must not leak into our config"
    # product-first budget
    assert config["schedule"]["max_products_on_linktree"] == 25
    assert config["schedule"]["max_total_buttons"] == 30
    # importer config
    assert config["import"]["limit_per_category"] == 8
    assert config["import"]["max_catalog_rows"] == 200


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
        "linktree": {"handle": "amazonfi", "include_social_links": True},
        "amazon": {"tag": "topreview0a3e-20", "marketplace": "com"},
        "social": {"instagram": "https://instagram.com/x",
                   "facebook": "https://facebook.com/x"},
        "schedule": {"max_products_on_linktree": 4, "max_total_buttons": 30,
                     "featured_products_per_day": 2},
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


def test_build_plan_is_product_first_and_valid():
    catalog, collections, config = _mini_world()
    day = date(2026, 12, 16)
    plan = build_plan(catalog, collections, config, featured_id="kitchen", day=day)

    assert plan[0].kind == "featured"
    assert plan[0].collection_id == "kitchen"
    assert "⭐" in plan[0].title
    # products come BEFORE any other collection button
    product_idx = [i for i, x in enumerate(plan) if x.kind == "product"]
    collection_idx = [i for i, x in enumerate(plan) if x.kind == "collection"]
    assert product_idx and collection_idx
    assert max(product_idx) < min(collection_idx)
    assert plan[1].kind == "product"
    # social links come last
    assert plan[-1].kind == "social" and plan[-2].kind == "social"
    # no duplicate urls
    urls = [i.url for i in plan]
    assert len(urls) == len(set(urls))
    # all Amazon product links are tagged
    for i in product_idx:
        assert "tag=topreview0a3e-20" in plan[i].url


def test_build_plan_respects_product_budget():
    catalog, collections, config = _mini_world()
    config["schedule"]["max_products_on_linktree"] = 2
    plan = build_plan(catalog, collections, config, featured_id="tech",
                      day=date(2026, 12, 16))
    assert len([i for i in plan if i.kind == "product"]) <= 2


def test_build_plan_total_cap_products_win():
    """max_total_buttons is a hard cap; products keep their slots, collections yield."""
    catalog, collections, config = _mini_world()
    config["schedule"]["max_total_buttons"] = 6  # 1 featured + 3 products + 2 social
    plan = build_plan(catalog, collections, config, featured_id="kitchen",
                      day=date(2026, 12, 16))
    assert len(plan) == 6
    assert len([i for i in plan if i.kind == "product"]) == 3  # budget fully used
    assert len([i for i in plan if i.kind == "collection"]) == 0  # no slots left
    assert len([i for i in plan if i.kind == "social"]) == 2     # reserved


def test_plan_fingerprint_changes_with_url():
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


def test_social_items_order_and_empty_urls_skipped():
    config = {"social": {"youtube": "https://youtube.com/x", "instagram": "https://ig/x",
                         "pinterest": "", "facebook": "", "tiktok": ""}}
    items = social_items(config)
    assert [i.title for i in items] == ["Instagram", "YouTube"]


# ------------------------------------------------------------- Best Sellers import

def test_extract_asin_forms():
    assert amazon_import.extract_asin("https://www.amazon.com/dp/B00006JSUA?tag=x") == "B00006JSUA"
    assert amazon_import.extract_asin(
        "https://www.amazon.com/gp/product/B09XS7JWHH/ref=something") == "B09XS7JWHH"
    assert amazon_import.extract_asin(
        "https://www.amazon.com/dp/b09hm94vds") == "B09HM94VDS"
    assert amazon_import.extract_asin("https://www.amazon.com/s?k=see+more") is None
    assert amazon_import.extract_asin("") is None


def test_candidates_from_pairs_dedupe_limit_and_priority():
    pairs = [
        ("https://www.amazon.com/dp/B00006JSUA?th=1", "Lodge 10.25-inch Cast Iron Skillet"),
        ("https://www.amazon.com/dp/B00006JSUA?th=1", "Lodge Skillet duplicate card"),
        ("https://www.amazon.com/s?k=see+more", "See more"),          # no ASIN
        ("https://www.amazon.com/dp/B09XS7JWHH", "x"),               # title too short
        ("https://www.amazon.com/dp/B09HM94VDS", "Logitech MX Master 3S Mouse"),
    ]
    seen: set[str] = set()
    stats: dict = {}
    rows = amazon_import.candidates_from_pairs(
        pairs, collection="tech", category_name="Electronics",
        seen=seen, limit=5, imported_on="2026-12-16", stats=stats)
    assert [r["title"] for r in rows] == [
        "Lodge 10.25-inch Cast Iron Skillet", "Logitech MX Master 3S Mouse"]
    # the duplicate B00006JSUA pair must be counted as already-seen
    assert stats.get("already_seen") == 1
    assert rows[0]["collection"] == "tech"
    assert rows[0]["status"] == "publish"
    assert rows[0]["priority"] == "50"          # manual rows keep their lower priority
    assert "auto-imported 2026-12-16" in rows[0]["note"]
    assert "B00006JSUA" in seen and "B09HM94VDS" in seen

    # limit stops after N, and seen prevents cross-category re-imports
    limited = amazon_import.candidates_from_pairs(
        pairs, collection="kitchen", category_name="Kitchen",
        seen=seen, limit=1, imported_on="2026-12-16")
    assert limited == []


def test_append_rows_and_existing_asins(tmp_path):
    catalog = tmp_path / "products.csv"
    row = {"asin": "B00006JSUA", "url": "", "title": "Skillet", "collection": "kitchen",
           "status": "publish", "priority": "50", "image_url": "", "note": "auto"}
    assert amazon_import.append_rows(catalog, [row]) == 1
    assert amazon_import.append_rows(catalog, []) == 0
    assert amazon_import.append_rows(catalog, [dict(row, asin="B09XS7JWHH")]) == 1
    rows = amazon_import.read_catalog_rows(catalog)
    assert len(rows) == 2
    assert amazon_import.existing_asins(catalog) == {"B00006JSUA", "B09XS7JWHH"}


def test_bestsellers_categories_map_to_real_collections():
    cats = amazon_import.load_categories(ROOT / "bestsellers.json")
    assert len(cats) >= 10
    collection_ids = {c["id"] for c in load_collections(ROOT / "collections.json")["collections"]}
    for cat in cats:
        assert cat["url"].startswith("https://www.amazon.com/")
        assert "/zgbs/" in cat["url"], f"not a Best Sellers URL: {cat['url']}"
        assert cat["collection"] in collection_ids, \
            f"{cat['id']} maps to unknown collection {cat['collection']}"


def test_load_categories_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        amazon_import.load_categories(tmp_path / "nope.json")


# ------------------------------------------------------------- linktree admin

def test_linktree_admin_uses_real_host():
    """admin.linktr.ee has NO DNS record — the real dashboard is linktr.ee/admin.

    (First live CI run died with net::ERR_NAME_NOT_RESOLVED; keep the typo
    from ever coming back.)
    """
    src = (ROOT / "linktree_admin.py").read_text(encoding="utf-8")
    assert "://admin.linktr.ee" not in src, "nonexistent host reintroduced"
    import linktree_admin
    assert linktree_admin.ADMIN_URL == "https://linktr.ee/admin"
    assert linktree_admin.LOGIN_URL == "https://linktr.ee/login"
    assert "https://linktr.ee/" in src


def test_linktree_admin_login_and_consent_handling():
    """Regression guards from the 2026-12-16 error-screenshot diagnosis."""
    src = (ROOT / "linktree_admin.py").read_text(encoding="utf-8")
    # login field is a text input "Email or username", not type=email only
    assert 'placeholder*="email"' in src
    # two-step form: the Continue click happens before the password step
    assert "continue" in src.lower()
    # cookie-consent overlay must be dismissed (it blocks pointer events)
    assert "_dismiss_consent" in src
    # exact-name Continue: never click "Continue with Google/Apple" (SSO
    # popups leave the form stuck — the 2026-12-17 run's failure mode)
    assert "^continue$" in src
    # step-2 wait surfaces the page's own message instead of a bare timeout
    assert "_wait_step2" in src and 'inner_text("body")' in src
    # password probe covers name/placeholder variants, not only type=password
    assert 'input[name*="password" i]' in src
    # failures must report page url/title for text-only diagnosis
    assert "page.url" in src and "page.title()" in src
    # login failure messages carry context
    assert "still on the login form" in src


def test_linktree_admin_bot_challenge_defenses():
    """Guards for the 2026-12-17 Cloudflare challenge at universal-login."""
    src = (ROOT / "linktree_admin.py").read_text(encoding="utf-8")
    # hide automation flags from the challenge
    assert "AutomationControlled" in src
    assert "navigator, 'webdriver'" in src
    # challenge window long enough for auto-resolving checks
    assert "_wait_step2(page, timeout_s: float = 40.0)" in src
    # challenge text recognized and explained in the error
    assert "just a moment" in src
    assert "making sure it's really you" in src
    # Netscape cookies.txt accepted (practical CI session seed)
    assert "Netscape" in src
    # real Google Chrome channel (bundled Chromium never cleared the
    # challenge), with a fallback launch when Chrome is absent
    assert 'channel="chrome"' in src
    assert src.count("playwright.chromium.launch") == 2
    # the stale hardcoded fake UA must stay gone — real browser UA instead
    assert "Chrome/124" not in src
    assert "user_agent" not in src.split("def sync_links")[1]
    wf = (ROOT / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
    assert "xvfb-run" in wf, "browser modes must run under Xvfb (headed)"
    assert 'LINKTREE_HEADLESS: "false"' in wf


def test_needs_login_catches_expired_session_screen():
    """2026-12-18: a rejected cookie landed on Linktree's expired-session
    screen (no email input) — the form-only probe missed it, login was
    skipped, and the run timed out on the links tab instead of falling
    back to the full login flow."""
    src = (ROOT / "linktree_admin.py").read_text(encoding="utf-8")
    assert "session has expired" in src
    assert "couldn't sign you in" in src
    # detection must route into the full (headed/stealth) login flow
    assert "_login(page, email, password)" in src
    # challenge hint offers both recovery paths
    assert "LINKTREE_COOKIES_JSON" in src
    assert "--mode auto" in src


def test_login_wall_rechecked_after_every_navigation():
    """2026-12-18: the expired screen painted only on the SECOND goto —
    recovery must re-check after every navigation, and _needs_login must
    wait for the async session validation before probing."""
    src = (ROOT / "linktree_admin.py").read_text(encoding="utf-8")
    assert "for attempt in range(2)" in src
    assert "networkidle" in src
    # recovery still routes through the full login flow
    assert "_login(page, email, password)" in src


def test_load_cookies_netscape_and_json(tmp_path):
    import linktree_admin

    txt = tmp_path / "cookies.txt"
    txt.write_text(
        "# Netscape HTTP Cookie File\n"
        ".linktr.ee\tTRUE\t/\tTRUE\t1893456000\tlinktree_session\tabc123\n"
        "linktr.ee\tFALSE\t/\tFALSE\t0\tflash\tseen\n",
        encoding="utf-8",
    )
    cookies = linktree_admin.load_cookies(txt)
    assert len(cookies) == 2
    first = cookies[0]
    assert first["name"] == "linktree_session"
    assert first["value"] == "abc123"
    assert first["domain"] == ".linktr.ee"
    assert first["expires"] == 1893456000.0
    assert first["secure"] is True
    assert "expires" not in cookies[1]  # 0 → session cookie, omitted

    js = tmp_path / "cookies.json"
    payload = [{"name": "a", "value": "b", "url": "https://linktr.ee/"}]
    js.write_text(json.dumps(payload), encoding="utf-8")
    assert linktree_admin.load_cookies(js) == payload

    bad = tmp_path / "empty.txt"
    bad.write_text("# nothing here\n", encoding="utf-8")
    with pytest.raises(ValueError):
        linktree_admin.load_cookies(bad)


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
    """No tag -> auto mode exits 3 before scraping or syncing (commissions!)."""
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


def test_auto_sync_failure_exits_2_not_creds_code(monkeypatch, tmp_path, capsys):
    """A browser/sync failure is exit 2 (operational), not 3 (missing creds)."""
    import linktree_admin

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LINKTREE_EMAIL", "owner@example.com")
    monkeypatch.setenv("LINKTREE_PASSWORD", "secret")
    monkeypatch.setattr(
        linktree_admin, "sync_links",
        lambda *a, **k: {"ok": False, "added": [], "updated": [], "skipped": [],
                         "errors": ["Page.goto: net::ERR_NAME_NOT_RESOLVED"]},
    )
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text((ROOT / "config.json").read_text(encoding="utf-8"),
                        encoding="utf-8")
    rc = auto_mod.main([
        "--mode", "auto", "--no-import", "--config", str(cfg_path),
        "--collections", str(ROOT / "collections.json"),
        "--catalog", str(ROOT / "catalog" / "products.csv"),
        "--date", "2026-12-16",
    ])
    assert rc == 2
    assert "sync failed" in capsys.readouterr().out.lower()


def test_auto_refuses_without_linktree_credentials(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LINKTREE_EMAIL", raising=False)
    monkeypatch.delenv("LINKTREE_PASSWORD", raising=False)
    monkeypatch.delenv("LINKTREE_COOKIES_JSON", raising=False)
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text((ROOT / "config.json").read_text(encoding="utf-8"),
                        encoding="utf-8")
    rc = auto_mod.main([
        "--mode", "auto", "--config", str(cfg_path),
        "--collections", str(ROOT / "collections.json"),
        "--catalog", str(ROOT / "catalog" / "products.csv"),
        "--date", "2026-12-16",
    ])
    assert rc == 3
    assert "Linktree credentials" in capsys.readouterr().out


# ------------------------------------------------------------- end to end

def test_seeded_repo_end_to_end_rehearsal():
    """Full plan from the real committed files must validate clean and obey caps."""
    config = load_config(ROOT / "config.json")
    collections = load_collections(ROOT / "collections.json")
    catalog = load_catalog(ROOT / "catalog" / "products.csv")
    day = date(2026, 12, 16)
    featured = featured_for_date(collections["collections"], day)
    plan = build_plan(catalog, collections, config, featured_id=featured, day=day)
    assert validate_plan(plan) == []
    products = [i for i in plan if i.kind == "product"]
    assert len(products) <= config["schedule"]["max_products_on_linktree"]
    assert len(plan) <= config["schedule"]["max_total_buttons"]
    assert auto_mod.linktree_url(config) == "https://linktr.ee/amazonfi"
