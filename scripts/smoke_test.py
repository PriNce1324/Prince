#!/usr/bin/env python3
"""End-to-end smoke test against a local mock Amazon server.

This exercises the *real* code path — priming, pagination, detail fetching,
parsing, Excel export — without touching Amazon. Useful when Amazon's HTML
changes: swap the mock pages for fresh saved ones and re-run.

    python scripts/smoke_test.py
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

FIXTURES = os.path.join(ROOT, "tests", "fixtures")


def read(name: str) -> str:
    with open(os.path.join(FIXTURES, name), "r", encoding="utf-8") as handle:
        return handle.read()


SEARCH_HTML = read("search_page.html")
PRODUCT_HTML = read("product_page.html")
CAPTCHA_HTML = read("captcha.html")


class MockAmazon(BaseHTTPRequestHandler):
    zip_applied = False
    request_log: list = []

    def log_message(self, *_args):  # silence the default access log
        pass

    def _send(self, status: int, body: str, content_type="text/html; charset=utf-8"):
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):  # noqa: N802 - http.server API
        parsed = urlparse(self.path)
        self.request_log.append(self.path)
        if parsed.path == "/":
            self._send(200, '<html><body><script>window.csrfToken="mock-token-1234567890ab";</script></body></html>')
        elif parsed.path.startswith("/s"):
            page = int(parse_qs(parsed.query).get("page", ["1"])[0])
            self._send(200, SEARCH_HTML if page == 1 else "<html><body>no more</body></html>")
        elif "/dp/" in parsed.path:
            self._send(200, PRODUCT_HTML)
        elif "get-rendered-address-selections" in parsed.path:
            zip_value = "10001" if MockAmazon.zip_applied else "90001"
            self._send(200, f'{{"selectedAddress":{{"zipCode":"{zip_value}"}}}}', "application/json")
        else:
            self._send(404, "not found")

    def do_POST(self):  # noqa: N802 - http.server API
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8", "replace")
        if "address-change" in self.path:
            if "10001" in body:
                MockAmazon.zip_applied = True
                self._send(200, '{"isValidAddress":1}', "application/json")
            else:
                self._send(200, '{"isValidAddress":0}', "application/json")
        else:
            self._send(404, "not found")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockAmazon)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Mock Amazon listening on http://127.0.0.1:{port}")

    from amazon_catalog.config import CategoryConfig, ScriptConfig
    from amazon_catalog.crawler import CatalogCrawler
    from amazon_catalog.exporter import write_catalog
    from amazon_catalog.net import HttpFetcher

    config = ScriptConfig(
        affiliate_tag="mytag-20",
        zip_code="10001",
        products_per_category=2,
        request_delay=0,
        detail_concurrency=1,
        categories=[CategoryConfig(name="Electronics", keyword="earbuds")],
    )
    config.validate()

    fetcher = HttpFetcher(config, logging.getLogger("smoke"))
    fetcher.base_url = f"http://127.0.0.1:{port}"  # mock server
    fetcher.detail_base_url = f"http://127.0.0.1:{port}"
    crawler = CatalogCrawler(config, fetcher, logging.getLogger("smoke"))

    result = crawler.run()
    output = os.path.join(ROOT, "output", "smoke_catalog.xlsx")
    path = write_catalog(result, output)

    print()
    print(f"ZIP status   : {fetcher.zip_confirmed} ({fetcher.zip_message})")
    print(f"Products     : {result.total_products}")
    print(f"Category     : {result.categories[0].name} / {result.categories[0].status}")
    print(f"Workbook     : {path}")
    print(f"Requests     : {len(MockAmazon.request_log)} -> {MockAmazon.request_log[:6]}")

    checks = {
        "zip applied": MockAmazon.zip_applied,
        "products scraped": result.total_products == 2,
        "affiliate links": all("tag=mytag-20" in p.affiliate_url for p in result.products),
        "descriptions": all(len(p.description) > 20 for p in result.products),
        "workbook written": os.path.exists(path),
    }
    print()
    failed = False
    for name, ok in checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        failed |= not ok
    server.shutdown()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
