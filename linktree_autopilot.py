#!/usr/bin/env python3
"""linktree-autopilot — daily Amazon-affiliate Linktree shop automation.

Linktree-only: this tool builds the day's button plan for your Linktree,
optionally tops up the catalog from Amazon Best Sellers, and syncs the plan
to your profile. It does NOT publish to Instagram, Facebook or anywhere else.

Modes:
  plan       build today's link plan and print it (no writes anywhere)
  rehearsal  plan + full validation + credential check (default, safe)
  import     only run the Best Sellers -> catalog importer
  auto       import (unless --no-import) + sync the plan to Linktree + state

Daily rotation is date-based (not counter-based), so GitHub's backup cron
slots can never double-shift the rotation or double-sync.

Credentials (never committed):
  LINKTREE_EMAIL, LINKTREE_PASSWORD, LINKTREE_COOKIES_JSON
  AMAZON_AFFILIATE_TAG, LINKTREE_HANDLE
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timezone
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
    """Which pieces auto mode needs right now (Linktree-only publishing)."""
    lt = config.get("linktree") or {}
    cookies_env = os.environ.get("LINKTREE_COOKIES_JSON")
    has_linktree = bool(
        (lt.get("email") and lt.get("password")) or cookies_env or cookie_file_path().is_file()
    )
    return {
        "linktree": has_linktree,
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


def current_day(config: dict, args: argparse.Namespace) -> date:
    tz_name = (config.get("schedule") or {}).get("timezone") or DEFAULT_TZ
    if args.date:
        return date.fromisoformat(args.date)
    return now_in_tz(tz_name).date()


# --------------------------------------------------------------- run commands

def build_daily_context(args: argparse.Namespace):
    config = apply_env_overrides(load_config(args.config))
    collections_cfg = load_collections(args.collections)
    catalog = load_catalog(args.catalog)
    day = current_day(config, args)
    featured = featured_for_date(collections_cfg["collections"], day)
    plan = build_plan(catalog, collections_cfg, config, featured_id=featured, day=day)
    return config, collections_cfg, catalog, day, featured, plan


def write_artifacts(day: date, plan: list[LinkItem], extra: dict | None = None) -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "date": day.isoformat(),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan": plan_to_dicts(plan),
        "fingerprint": plan_fingerprint(plan),
    }
    if extra:
        payload.update(extra)
    out = RUNS_DIR / f"plan-{day.isoformat()}.json"
    save_json_atomic(out, payload)
    return out


def cmd_plan(args: argparse.Namespace) -> int:
    _config, _cols, _cat, day, featured, plan = build_daily_context(args)
    print(f"\nLinktree plan for {day.isoformat()} — featured: {featured}")
    print_table([(i.kind, i.title, i.url) for i in plan])
    print(f"\ntarget: {linktree_url(_config)}  buttons: {len(plan)}")
    print(f"fingerprint: {plan_fingerprint(plan)}")
    out = write_artifacts(day, plan, {"mode": "plan"})
    print(f"written: {out}")
    return 0


def cmd_rehearsal(args: argparse.Namespace) -> int:
    config, _cols, _cat, day, featured, plan = build_daily_context(args)
    print(f"\n=== REHEARSAL {day.isoformat()} — featured: {featured} ===")
    print_table([(i.kind, i.title, i.url) for i in plan])
    problems = validate_plan(plan)
    print(f"\nplan checks: {'OK' if not problems else 'FAILED'} "
          f"({len(plan)} buttons)")
    for problem in problems:
        print(f"  ✗ {problem}")

    creds = credential_report(config)
    print("\ncredential check (needed for --mode auto):")
    for channel in ("linktree", "amazon_tag"):
        mark = "✓" if creds[channel] else "✗"
        print(f"  {mark} {channel}")
    if not creds["linktree"]:
        print("    → set LINKTREE_EMAIL + LINKTREE_PASSWORD (or LINKTREE_COOKIES_JSON)")
    if not creds["amazon_tag"]:
        print("    → set config.json → amazon.tag (or secret AMAZON_AFFILIATE_TAG)")

    out = write_artifacts(day, plan, {"mode": "rehearsal", "problems": problems})
    print(f"\nwritten: {out}")
    return 2 if problems else 0


def cmd_import(args: argparse.Namespace) -> int:
    """Best Sellers -> catalog only; no Linktree credentials needed."""
    import amazon_import

    config = apply_env_overrides(load_config(args.config))
    print("importing Amazon Best Sellers into the catalog ...")
    report = amazon_import.run_import(
        config,
        catalog_path=args.catalog,
        headless=os.environ.get("LINKTREE_HEADLESS", "true").lower() != "false",
    )
    for cat_id, count in report.get("per_category", {}).items():
        print(f"  + {count:>2}  {cat_id}")
    for err in report.get("errors", []):
        print(f"  ! {err}")
    print(f"imported: {report.get('imported', 0)} new products "
          f"(catalog rows now: {len(amazon_import.read_catalog_rows(args.catalog))})")
    if report.get("note"):
        print(f"note: {report['note']}")
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    save_json_atomic(RUNS_DIR / "import-latest.json",
                     {"date": date.today().isoformat(), **report})
    if not report.get("ok", True):
        print(f"::error::import failed: {report.get('error') or report.get('errors')}")
        return 2
    return 0


def cmd_auto(args: argparse.Namespace) -> int:
    config = apply_env_overrides(load_config(args.config))
    day = current_day(config, args)
    state = load_state()

    skip, gate_message = state_gate(state, day, "auto", args.force)
    if skip:
        print(gate_message)
        return 0

    creds = credential_report(config)
    if not creds["amazon_tag"]:
        print("::error::Amazon Associates tag is not configured — set config.json "
              "-> amazon.tag or secret AMAZON_AFFILIATE_TAG "
              "(without it every click earns nothing)")
        return 3
    if not creds["linktree"]:
        print("::error::auto mode needs Linktree credentials "
              "(LINKTREE_EMAIL + LINKTREE_PASSWORD, or LINKTREE_COOKIES_JSON)")
        return 3

    # ---- top up the catalog from Amazon Best Sellers (unless disabled) ----
    import_report = None
    if not args.no_import:
        import amazon_import

        print("step 1/2: importing Best Sellers into the catalog ...")
        import_report = amazon_import.run_import(
            config,
            catalog_path=args.catalog,
            headless=os.environ.get("LINKTREE_HEADLESS", "true").lower() != "false",
        )
        print(f"  imported {import_report.get('imported', 0)} new products")
        for err in import_report.get("errors", [])[:5]:
            print(f"  ! {err}")
        # A blocked import is a warning, not a failure — the existing
        # catalog still syncs; only a total import failure with an empty
        # catalog would leave nothing to publish.

    # ---- build + validate the plan from the (possibly topped-up) catalog --
    collections_cfg = load_collections(args.collections)
    catalog = load_catalog(args.catalog)
    featured = featured_for_date(collections_cfg["collections"], day)
    plan = build_plan(catalog, collections_cfg, config, featured_id=featured, day=day)

    problems = validate_plan(plan)
    if problems:
        print("plan validation failed — nothing was synced:")
        for problem in problems:
            print(f"  ✗ {problem}")
        write_artifacts(day, plan, {"mode": "auto", "import": import_report,
                                    "problems": problems})
        return 2

    # ---- sync the plan to Linktree ---------------------------------------
    print(f"step 2/2: syncing {len(plan)} buttons to {linktree_url(config)} ...")
    import linktree_admin

    lt = config.get("linktree") or {}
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
    print(f"  added={len(report.get('added', []))} "
          f"updated={len(report.get('updated', []))} "
          f"skipped={len(report.get('skipped', []))} "
          f"errors={len(report.get('errors', []))}")
    for err in report.get("errors", [])[:5]:
        print(f"  ! {err}")
    if not report.get("ok"):
        write_artifacts(day, plan, {"mode": "auto", "linktree": report,
                                    "import": import_report})
        print(f"::error::Linktree sync failed: {report.get('error') or report.get('errors')}")
        return 2

    # ---- persist state (marks today complete for the gate) ---------------
    state.update({
        "last_completed_date": day.isoformat(),
        "featured_collection": featured,
        "last_plan_fingerprint": plan_fingerprint(plan),
        "last_run_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
    save_json_atomic(STATE_FILE, state)
    out = write_artifacts(day, plan, {
        "mode": "auto",
        "linktree": {k: report.get(k) for k in ("added", "updated", "skipped", "errors")},
        "import": import_report,
    })
    print(f"\n✓ daily sync complete for {day.isoformat()} — artifacts: {out}")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    """Interactive one-time wizard."""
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

    save_json_atomic(Path(args.config), config)
    print(f"\nsaved {args.config} — remember: never commit real passwords "
          f"(they belong in CI secrets, see README).")
    return 0


# ----------------------------------------------------------------------- cli

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="linktree_autopilot.py",
        description="Daily Amazon-affiliate Linktree shop automation (Linktree only)",
    )
    parser.add_argument("--mode",
                        choices=["plan", "rehearsal", "import", "auto"],
                        default="rehearsal",
                        help="plan = print, rehearsal = validate (default), "
                             "import = Best Sellers only, auto = import + sync")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_FILE))
    parser.add_argument("--collections", default=str(DEFAULT_COLLECTIONS_FILE))
    parser.add_argument("--catalog", default=str(DEFAULT_CATALOG_FILE))
    parser.add_argument("--date", default="", help="override today's date (YYYY-MM-DD), for testing")
    parser.add_argument("--force", action="store_true",
                        help="run even if today's auto run already completed")
    parser.add_argument("--no-import", action="store_true",
                        help="auto mode: skip the Best Sellers catalog top-up")
    parser.add_argument("--setup", action="store_true", help="interactive config wizard")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.setup:
        return cmd_setup(args)
    try:
        if args.mode == "plan":
            return cmd_plan(args)
        if args.mode == "import":
            return cmd_import(args)
        if args.mode == "auto":
            return cmd_auto(args)
        return cmd_rehearsal(args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"::error::{exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
