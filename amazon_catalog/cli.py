"""Command-line interface.

Examples
--------
Build the full catalog from config.yaml::

    python -m amazon_catalog.cli --config config.yaml

Quick test with one category and only 10 products::

    python -m amazon_catalog.cli --tag mytag-20 --limit 10 --categories Electronics

Preview the Excel layout without scraping::

    python -m amazon_catalog.cli --demo --tag demo-20 --limit 5
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
from datetime import datetime
from typing import Dict, List, Optional

from ._deps import check_dependencies

# Fail with a readable message (exit code 3) instead of a ModuleNotFoundError
# traceback when setup has not been run yet.
check_dependencies()

from .config import (  # noqa: E402 - must follow the dependency check
    DEFAULT_CONFIG_PATH,
    TEMPLATE_CONFIG_PATH,
    ConfigError,
    ScriptConfig,
    load_config,
)
from .crawler import CatalogCrawler  # noqa: E402
from .demo import build_demo_result
from .exporter import write_catalog, write_csv
from .engines import create_fetcher
from .utils import utc_now_iso

LOG = logging.getLogger("amazon_catalog")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="amazon-catalog",
        description="Scrape Amazon (ZIP 10001) into an affiliate-ready Excel catalog.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--config", "-c", default=None, help="YAML config file (default: config.yaml)")
    parser.add_argument("--tag", "-t", default=None, help="Amazon Associates tag, e.g. mytag-20")
    parser.add_argument("--zip", dest="zip_code", default=None, help="Delivery ZIP (default 10001)")
    parser.add_argument("--limit", type=int, default=None, help="Products per category (default 50)")
    parser.add_argument("--categories", nargs="*", default=None,
                        help="Only scrape these category names/keywords")
    parser.add_argument("--output", "-o", default=None, help="Output .xlsx path")
    parser.add_argument("--csv", action="store_true", help="Also write a CSV next to the workbook")
    parser.add_argument("--engine", choices=["requests", "browser", "auto"], default=None)
    parser.add_argument("--delay", type=float, default=None, help="Base delay between requests (s)")
    parser.add_argument("--concurrency", type=int, default=None, help="Parallel product-page fetches")
    parser.add_argument("--no-descriptions", action="store_true", help="Skip product page visits")
    parser.add_argument("--include-sponsored", action="store_true", help="Keep sponsored results")
    parser.add_argument("--sort", default=None,
                        choices=["featured", "price-asc", "price-desc", "rating", "newest"])
    parser.add_argument("--proxy", default=None, help="Proxy URL (http://user:pass@host:port)")
    parser.add_argument("--cookies", default=None, help="Netscape cookies.txt for session warming")
    parser.add_argument("--resume", action="store_true", help="Resume from the checkpoint file")
    parser.add_argument("--demo", action="store_true", help="Generate sample data (no network access)")
    parser.add_argument("--init-config", action="store_true", help="Copy the template to config.yaml")
    parser.add_argument("--verbose", "-v", action="count", default=0, help="-v info, -vv debug")
    parser.add_argument("--version", action="version", version="%(prog)s 1.0.0")
    return parser


def resolve_config(args) -> ScriptConfig:
    overrides: Dict[str, object] = {
        "affiliate_tag": args.tag,
        "zip_code": args.zip_code,
        "products_per_category": args.limit,
        "engine": args.engine,
        "request_delay": args.delay,
        "detail_concurrency": args.concurrency,
        "sort": args.sort,
        "proxy_url": args.proxy,
        "cookies_file": args.cookies,
        "output_path": args.output,
    }
    if args.no_descriptions:
        overrides["fetch_descriptions"] = False
    if args.include_sponsored:
        overrides["include_sponsored"] = True

    config_path = args.config
    if config_path is None and not os.path.exists(DEFAULT_CONFIG_PATH) and os.path.exists(TEMPLATE_CONFIG_PATH):
        config_path = TEMPLATE_CONFIG_PATH

    if config_path is None and args.tag is None:
        raise ConfigError(
            "No config found and no --tag given. Either copy "
            f"{TEMPLATE_CONFIG_PATH} to config.yaml, or run: "
            "python -m amazon_catalog.cli --tag yourtag-20"
        )
    config = load_config(config_path, overrides)

    if args.categories:
        wanted = {name.strip().lower() for name in args.categories}
        selected = [
            category for category in config.categories
            if category.name.lower() in wanted or category.keyword.lower() in wanted
        ]
        if not selected:
            available = ", ".join(category.name for category in config.categories[:8]) + ", ..."
            raise ConfigError(
                f"None of {sorted(wanted)} matched a configured category. Available: {available}"
            )
        config.categories = selected
    return config


def default_output_path(config) -> str:
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    return os.path.join("output", f"amazon_catalog_{stamp}.xlsx")


def setup_logging(verbosity: int) -> None:
    level = logging.WARNING
    if verbosity == 1:
        level = logging.INFO
    elif verbosity >= 2:
        level = logging.DEBUG
    logging.basicConfig(
        level=level,
        format="%(asctime)s  %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )


def _progress_printer():
    def on_progress(result) -> None:
        done = len(result.categories)
        if done and result.products:
            LOG.info("    checkpoint: %d products saved so far", result.total_products)
    return on_progress


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(args.verbose)

    if args.init_config:
        if os.path.exists(DEFAULT_CONFIG_PATH):
            print(f"{DEFAULT_CONFIG_PATH} already exists; leaving it untouched.")
            return 0
        shutil.copyfile(TEMPLATE_CONFIG_PATH, DEFAULT_CONFIG_PATH)
        print(f"Created {DEFAULT_CONFIG_PATH}. Add your affiliate tag, then run the script.")
        return 0

    try:
        config = resolve_config(args)
    except ConfigError as exc:
        LOG.error("Configuration error: %s", exc)
        return 2

    output_path = config.output_path or default_output_path(config)

    if args.demo:
        LOG.info("Generating demo catalog (%d categories x %d products) ...",
                 len(config.categories), config.products_per_category)
        result = build_demo_result(config)
        path = write_catalog(result, output_path)
        print(f"\nDemo catalog written: {path}")
        print(f"  {result.total_products} products across {len(result.categories)} categories")
        if args.csv:
            print(f"  CSV: {write_csv(result, os.path.splitext(path)[0] + '.csv')}")
        return 0

    fetcher = create_fetcher(config, LOG)
    crawler = CatalogCrawler(config, fetcher, LOG)
    checkpoint = crawler.checkpoint_path(config, output_path)

    partial = None
    if args.resume:
        partial = crawler.load_checkpoint(checkpoint)
        if partial and partial.products:
            LOG.info(
                "Resuming from %s: %d products already collected",
                checkpoint,
                partial.total_products,
            )
        else:
            partial = None

    def checkpoint_progress(snapshot) -> None:
        _progress_printer()(snapshot)
        crawler.save_checkpoint(snapshot, checkpoint)

    try:
        result = crawler.run(on_progress=checkpoint_progress, partial=partial)
    except KeyboardInterrupt:
        print("\nInterrupted — no workbook was written. Re-run with --resume to continue.")
        return 130
    finally:
        fetcher.close()

    if not result.products:
        print("\nNo products were collected.")
        if result.warnings:
            for warning in result.warnings:
                print(f"  ! {warning}")
        return 1

    path = write_catalog(result, output_path)
    crawler.save_checkpoint(result, checkpoint)
    if args.csv:
        write_csv(result, os.path.splitext(path)[0] + ".csv")

    print()
    print("=" * 62)
    print(f"Catalog written: {path}")
    print(f"  Products : {result.total_products}")
    print(f"  Categories: {len(result.categories)}")
    print(f"  ZIP      : {config.zip_code} ({fetcher.zip_message})")
    print(f"  Finished : {result.finished_at or utc_now_iso()}")
    partial = [c for c in result.categories if c.status != "completed"]
    if partial:
        print("  Short categories:")
        for stats in partial:
            print(f"    - {stats.name}: {stats.collected}/{stats.target} ({stats.status})")
    for warning in result.warnings:
        print(f"  ! {warning}")
    print("=" * 62)
    return 0 if not result.blocked else 1


if __name__ == "__main__":
    sys.exit(main())
