#!/usr/bin/env python3
"""linktree-autopilot — daily Amazon-affiliate Linktree shop + social publishing.

Like pinterest-autopilot, but the destination is your Linktree:

  plan       build today's link plan and print it (no writes anywhere)
  rehearsal  plan + full validation + caption previews + credential check
  auto       sync the plan to Linktree, publish IG/FB posts, save state

Daily rotation is date-based (not counter-based), so GitHub's backup cron
slots can never double-shift the rotation or double-post.

Credentials (never committed):
  LINKTREE_EMAIL, LINKTREE_PASSWORD, LINKTREE_COOKIES_JSON
  META_ACCESS_TOKEN, META_PAGE_ID, META_IG_USER_ID, META_GRAPH_VERSION
  AMAZON_AFFILIATE_TAG, LINKTREE_HANDLE
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from linktree_plan import (
    DEFAULT_CATALOG_FILE,
    DEFAULT_COLLECTIONS_FILE,
    DEFAULT_CONFIG_FILE,
    LinkItem,
    build_plan,
    featured_for_date,
    load_catalog,
    load_collections,
    load_config,
    plan_fingerprint,
    plan_to_dicts,
    validate_plan,
)
from social_captions import daily_post

STATE_DIR = Path("state")
RUNS_DIR = Path("runs")
STATE_FILE = STATE_DIR / "rotation_state.json"
DEFAULT_TZ = "Asia/Karachi"


# ------------------------------------------------------------------- helpers

def resolve_tz(name: str = DEFAULT_TZ):
    try:
        return ZoneInfo(name)
    except Exception:  # noqa: BLE001 - unknown tz falls back to UTC
        return ZoneInfo("UTC")


def now_in_tz(name: str = DEFAULT_TZ) -> datetime:
    return datetime.now(resolve_tz(name))


def save_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load_state(path: Path = STATE_FILE) -> dict:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    return {"last_completed_date": "", "rotation_index": 0, "last_plan_fingerprint": ""}


def state_gate(state: dict, today: date, mode: str, force: bool) -> tuple[bool, str]:
    """Backup cron slots must exit green when today's auto run is done.

    Returns (skip, message). Only `auto` mode without --force can be gated.
    """
    if mode != "auto" or force:
        return False, ""
    if state.get("last_completed_date") == today.isoformat():
        featured = state.get("featured_collection") or "?"
        return True, (
            f"Today's run already completed for {today.isoformat()} "
            f"[featured: {featured}] — backup schedule slot skipped cleanly."
        )
    return False, ""


def apply_env_overrides(config: dict) -> dict:
    """Environment (CI secrets) wins over config.json for anything secret."""
    config.setdefault("linktree", {})
    config.setdefault("amazon", {})
    if os.environ.get("LINKTREE_HANDLE"):
        config["linktree"]["handle"] = os.environ["LINKTREE_HANDLE"]
    if os.environ.get("LINKTREE_EMAIL"):
        config["linktree"]["email"] = os.environ["LINKTREE_EMAIL"]
    if os.environ.get("LINKTREE_PASSWORD"):
        config["linktree"]["password"] = os.environ["LINKTREE_PASSWORD"]
    if os.environ.get("AMAZON_AFFILIATE_TAG"):
        config["amazon"]["tag"] = os.environ["AMAZON_AFFILIATE_TAG"]
    return config


def linktree_url(config: dict) -> str:
    handle = (config.get("linktree") or {}).get("handle") or ""
    if not handle:
        raise ValueError("linktree.handle is not configured")
    return f"https://linktr.ee/{handle}"


def cookie_file_path() -> Path:
    return Path.home() / ".cache" / "linktree_autopilot" / "linktree_session_cookies.json"


def credential_report(config: dict) -> dict:
    """Which channels could actually run in auto mode right now."""
    lt = config.get("linktree") or {}
    meta = config.get("meta") or {}
    meta_token = os.environ.get("META_ACCESS_TOKEN") or meta.get("access_token") or ""
    meta_page = os.environ.get("META_PAGE_ID") or meta.get("page_id") or ""
    meta_ig = (
        os.environ.get("META_IG_USER_ID")
        or meta.get("instagram_business_account_id")
        or ""
    )
    cookies_env = os.environ.get("LINKTREE_COOKIES_JSON")
    has_linktree = bool(
        (lt.get("email") and lt.get("password")) or cookies_env or cookie_file_path().is_file()
    )
    return {
        "linktree": has_linktree,
        "facebook": bool(meta_token and meta_page),
        "instagram": bool(meta_token and meta_ig),
        "any_social": bool(meta_token and (meta_page or meta_ig)),
        "amazon_tag": bool((config.get("amazon") or {}).get("tag")),
    }


def print_table(rows: list[tuple[str, str, str]]) -> None:
    if not rows:
        return
    w0 = max(len(r[0]) for r in rows)
    w1 = max(len(r[1]) for r in rows)
    print(f"  {'#'.rjust(3)}  {'kind'.ljust(w0)}  {'title'.ljust(w1)}  url")
    print(f"  {'-' * 3}  {'-' * w0}  {'-' * w1}  {'-' * 40}")
    for idx, (kind, title, url) in enumerate(rows, start=1):
        print(f"  {idx:>3}  {kind.ljust(w0)}  {title.ljust(w1)}  {url}")


# --------------------------------------------------------------- run commands

def build_daily_context(args: argparse.Namespace):
    config = apply_env_overrides(load_config(args.config))
    collections_cfg = load_collections(args.collections)
    catalog = load_catalog(args.catalog)
    tz_name = (config.get("schedule") or {}).get("timezone") or DEFAULT_TZ
    if args.date:
        day = date.fromisoformat(args.date)
    else:
        day = now_in_tz(tz_name).date()
    featured = featured_for_date(collections_cfg["collections"], day)
    plan = build_plan(catalog, collections_cfg, config, featured_id=featured, day=day)
    post = daily_post(plan, config, collections_cfg, day, linktree_url(config))
    return config, collections_cfg, catalog, day, featured, plan, post


def write_artifacts(day: date, plan: list[LinkItem], post: dict, extra: dict | None = None) -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "date": day.isoformat(),
        "generated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "plan": plan_to_dicts(plan),
        "fingerprint": plan_fingerprint(plan),
        "post": post,
    }
    if extra:
        payload.update(extra)
    out = RUNS_DIR / f"plan-{day.isoformat()}.json"
    save_json_atomic(out, payload)
    return out


def cmd_plan(args: argparse.Namespace) -> int:
    _config, _cols, _cat, day, featured, plan, post = build_daily_context(args)
    print(f"\nLinktree plan for {day.isoformat()} — featured: {featured}")
    print_table([(i.kind, i.title, i.url) for i in plan])
    print(f"\nfingerprint: {plan_fingerprint(plan)}")
    out = write_artifacts(day, plan, post, {"mode": "plan"})
    print(f"written: {out}")
    return 0


def cmd_rehearsal(args: argparse.Namespace) -> int:
    config, _cols, _cat, day, featured, plan, post = build_daily_context(args)
    print(f"\n=== REHEARSAL {day.isoformat()} — featured: {featured} ===")
    print_table([(i.kind, i.title, i.url) for i in plan])
    problems = validate_plan(plan)
    print(f"\nplan checks: {'OK' if not problems else 'FAILED'}")
    for problem in problems:
        print(f"  ✗ {problem}")

    creds = credential_report(config)
    print("\ncredential check (needed for --mode auto):")
    for channel in ("linktree", "facebook", "instagram"):
        mark = "✓" if creds[channel] else "✗"
        print(f"  {mark} {channel}")
    if not creds["linktree"]:
        print("    → set LINKTREE_EMAIL + LINKTREE_PASSWORD (or LINKTREE_COOKIES_JSON)")
    if not creds["any_social"]:
        print("    → set META_ACCESS_TOKEN + META_PAGE_ID (+ META_IG_USER_ID for Instagram)")
    if not creds["amazon_tag"]:
        print("  ! amazon Associates tag not set — product links would carry NO tag")
        print("    → set config.json → amazon.tag (or secret AMAZON_AFFILIATE_TAG)")

    print(f"\nInstagram caption ({len(post['instagram'])} chars):")
    print("-" * 60)
    print(post["instagram"])
    print("-" * 60)
    print(f"\nFacebook caption ({len(post['facebook'])} chars):")
    print("-" * 60)
    print(post["facebook"])
    print("-" * 60)

    out = write_artifacts(day, plan, post, {"mode": "rehearsal", "problems": problems})
    print(f"\nwritten: {out}")
    return 2 if problems else 0


def cmd_auto(args: argparse.Namespace) -> int:
    config, _cols, _cat, day, featured, plan, post = build_daily_context(args)
    state = load_state()

    skip, gate_message = state_gate(state, day, "auto", args.force)
    if skip:
        print(gate_message)
        return 0

    problems = validate_plan(plan)
    if problems:
        print("plan validation failed — nothing was published:")
        for problem in problems:
            print(f"  ✗ {problem}")
        return 2

    creds = credential_report(config)
    only = args.only or "all"

    if not creds["amazon_tag"]:
        print("::error::Amazon Associates tag is not configured — set config.json "
              "-> amazon.tag or secret AMAZON_AFFILIATE_TAG "
              "(without it every click earns nothing)")
        return 3

    summary: dict = {"date": day.isoformat(), "featured": featured, "channels": {}}

    # ---- Linktree sync --------------------------------------------------
    if only in ("all", "linktree"):
        if not creds["linktree"]:
            print("::error::auto mode needs Linktree credentials "
                  "(LINKTREE_EMAIL + LINKTREE_PASSWORD, or LINKTREE_COOKIES_JSON)")
            return 3
        import linktree_admin

        lt = config.get("linktree") or {}
        print(f"syncing {len(plan)} links to linktr.ee/{lt.get('handle')} ...")
        report = linktree_admin.sync_links(
            lt.get("handle", ""),
            plan,
            email=lt.get("email") or "",
            password=lt.get("password") or "",
            cookies_file=cookie_file_path(),
            headless=os.environ.get("LINKTREE_HEADLESS", "true").lower() != "false",
            new_links_appear=lt.get("new_links_appear", "top"),
            artifacts_dir=RUNS_DIR,
        )
        summary["channels"]["linktree"] = report
        print(f"  added={len(report.get('added', []))} "
              f"updated={len(report.get('updated', []))} "
              f"skipped={len(report.get('skipped', []))} "
              f"errors={len(report.get('errors', []))}")
        for err in report.get("errors", [])[:5]:
            print(f"  ! {err}")
        if not report.get("ok"):
            print(f"::error::Linktree sync failed: {report.get('error') or report.get('errors')}")
            write_artifacts(day, plan, post, {"mode": "auto", "summary": summary})
            return 3

    # ---- Social publishing ---------------------------------------------
    if only in ("all", "social"):
        if not creds["any_social"]:
            print("::error::auto mode needs Meta credentials "
                  "(META_ACCESS_TOKEN + META_PAGE_ID / META_IG_USER_ID)")
            write_artifacts(day, plan, post, {"mode": "auto", "summary": summary})
            return 3
        from social_publish import publish_social

        results = publish_social(post, config, dry_run=False, only=only)
        summary["channels"]["social"] = results
        failed = [r for r in results if r["status"] == "failed"]
        for result in results:
            mark = {"published": "✓", "failed": "✗", "skipped": "○"}.get(result["status"], "?")
            print(f"  {mark} {result['platform']}: {result['status']} — {result['detail']}")
        if failed:
            write_artifacts(day, plan, post, {"mode": "auto", "summary": summary})
            print("::error::social publishing had failures")
            return 3

    # ---- persist state (marks today complete for the gate) --------------
    state.update({
        "last_completed_date": day.isoformat(),
        "featured_collection": featured,
        "last_plan_fingerprint": plan_fingerprint(plan),
        "last_run_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
    })
    save_json_atomic(STATE_FILE, state)
    out = write_artifacts(day, plan, post, {"mode": "auto", "summary": summary})
    print(f"\n✓ daily run complete for {day.isoformat()} — artifacts: {out}")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    """Interactive one-time wizard (like publish.bat in pinterest-autopilot)."""
    config = load_config(args.config)

    def ask(label: str, current: str = "") -> str:
        try:
            value = input(f"{label} [{current}]: ").strip()
        except EOFError:
            return current
        return value or current

    lt = config.setdefault("linktree", {})
    lt["handle"] = ask("Linktree handle", lt.get("handle", ""))
    lt["email"] = ask("Linktree login email", lt.get("email", ""))
    lt["password"] = ask("Linktree login password", lt.get("password", ""))

    amazon = config.setdefault("amazon", {})
    amazon["tag"] = ask("Amazon Associates tag", amazon.get("tag", ""))

    meta = config.setdefault("meta", {})
    meta["access_token"] = ask("Meta access token", meta.get("access_token", ""))
    meta["page_id"] = ask("Facebook Page ID", meta.get("page_id", ""))
    meta["instagram_business_account_id"] = ask(
        "Instagram business account ID", meta.get("instagram_business_account_id", "")
    )

    save_json_atomic(Path(args.config), config)
    print(f"\nsaved {args.config} — remember: never commit real passwords/tokens "
          f"(they belong in CI secrets, see README).")
    return 0


# ----------------------------------------------------------------------- cli

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="linktree_autopilot.py",
        description="Daily Linktree shop + Instagram/Facebook publishing automation",
    )
    parser.add_argument("--mode", choices=["plan", "rehearsal", "auto"], default="rehearsal",
                        help="plan = print only, rehearsal = validate (default), auto = publish")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_FILE))
    parser.add_argument("--collections", default=str(DEFAULT_COLLECTIONS_FILE))
    parser.add_argument("--catalog", default=str(DEFAULT_CATALOG_FILE))
    parser.add_argument("--date", default="", help="override today's date (YYYY-MM-DD), for testing")
    parser.add_argument("--force", action="store_true",
                        help="run even if today's auto run already completed")
    parser.add_argument("--only", choices=["all", "linktree", "social"], default="all",
                        help="limit auto mode to one channel")
    parser.add_argument("--setup", action="store_true", help="interactive config wizard")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.setup:
        return cmd_setup(args)
    try:
        if args.mode == "plan":
            return cmd_plan(args)
        if args.mode == "auto":
            return cmd_auto(args)
        return cmd_rehearsal(args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"::error::{exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
