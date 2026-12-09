"""Browser rendering engine (optional).

Amazon's HTML is mostly static, so the ``requests`` engine is faster and works
for most runs.  Some IPs/regions trigger heavier bot checks though; for those,
``--engine browser`` renders pages in a real headless Chromium with a persistent
profile, which looks like an ordinary visitor.

Install the extras first::

    pip install -r requirements-browser.txt
    playwright install chromium
"""

from __future__ import annotations

import time
from typing import Dict, Optional, Tuple

from .config import ScriptConfig
from .net import DEFAULT_UA, BlockedError, FetchResult, looks_blocked


class BrowserFetcher:
    """Drop-in replacement for :class:`amazon_catalog.net.HttpFetcher`."""

    def __init__(self, config: ScriptConfig, logger, sleep=time.sleep):
        self.config = config
        self.log = logger
        self._sleep = sleep
        self.base_url = f"https://{config.marketplace}"
        self.zip_confirmed = False
        self.zip_message = "not attempted"
        self._playwright = None
        self._browser = None
        self._context = None
        self._last_request = 0.0

    # -- lifecycle ------------------------------------------------------------
    def _ensure_browser(self):
        if self._context is not None:
            return
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "The browser engine needs Playwright. Install it with:\n"
                "  pip install -r requirements-browser.txt\n"
                "  playwright install chromium"
            ) from exc
        self._playwright = sync_playwright().start()
        launch_options: Dict[str, object] = {
            "headless": True,
            "args": ["--disable-blink-features=AutomationControlled"],
        }
        if self.config.proxy_url:
            launch_options["proxy"] = {"server": self.config.proxy_url}
        self._browser = self._playwright.chromium.launch(**launch_options)
        self._context = self._browser.new_context(
            user_agent=self.config.user_agent or DEFAULT_UA,
            locale="en-US",
            viewport={"width": 1366, "height": 900},
            timezone_id="America/New_York",
        )
        if self.config.cookies_file:
            try:
                self._context.add_cookies(self._read_cookies(self.config.cookies_file))
            except Exception as exc:  # noqa: BLE001 - cookies are a best-effort bonus
                self.log.debug("cookie import failed: %s", exc)

    @staticmethod
    def _read_cookies(path: str):
        import json

        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read().strip()
        if text.startswith("["):
            return json.loads(text)
        cookies = []
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) >= 7:
                domain, _flag, cpath, _secure, _exp, name, value = parts[:7]
                cookies.append(
                    {"name": name, "value": value, "domain": domain, "path": cpath or "/"}
                )
        return cookies

    # -- fetching -------------------------------------------------------------
    def _throttle(self) -> None:
        wait = self.config.request_delay + 0.2 - (time.monotonic() - self._last_request)
        if wait > 0:
            self._sleep(wait)
        self._last_request = time.monotonic()

    def get(
        self,
        url: str,
        *,
        headers: Optional[Dict[str, str]] = None,
        allow_redirects: bool = True,
        raise_on_block: bool = True,
    ) -> FetchResult:
        self._ensure_browser()
        self._throttle()
        page = self._context.new_page()
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=self.config.timeout * 1000)
            try:
                page.wait_for_selector("#productTitle, [data-component-type='s-search-result']", timeout=6000)
            except Exception:  # noqa: BLE001 - not every page has one of those
                pass
            html = page.content()
            status = response.status if response else 200
            final_url = page.url
        finally:
            page.close()

        if looks_blocked(status, html) and raise_on_block:
            raise BlockedError(f"Browser hit a bot wall (HTTP {status}) for {url}")
        if status >= 400 and status not in (403, 429):
            from .net import FetchError

            raise FetchError(f"HTTP {status} for {url}")
        return FetchResult(status, html, final_url)

    def search_url(self, query: str, page: int, node_id: str = "") -> str:
        from urllib.parse import quote

        params = f"k={quote(query)}&page={page}&language=en_US"
        if node_id:
            params += f"&rh=n%3A{node_id}"
        return f"{self.base_url}/s?{params}"

    # -- ZIP priming ----------------------------------------------------------
    def prime(self) -> None:
        self._ensure_browser()
        self.log.info("Opening %s in a browser ...", self.base_url)
        page = self._context.new_page()
        try:
            page.goto(f"{self.base_url}/?language=en_US", wait_until="domcontentloaded",
                      timeout=self.config.timeout * 1000)
            html = page.content()
            if looks_blocked(200, html):
                self.zip_message = "blocked before the storefront loaded"
                raise BlockedError("Amazon bot wall on the storefront")
            self.zip_confirmed, self.zip_message = self._apply_zip(page)
        finally:
            page.close()
        if self.zip_confirmed:
            self.log.info("Delivery ZIP set to %s.", self.config.zip_code)
        else:
            self.log.warning(
                "Could not confirm delivery ZIP %s (%s). US prices are national; "
                "verify a few rows before publishing.",
                self.config.zip_code,
                self.zip_message,
            )

    def _apply_zip(self, page) -> Tuple[bool, str]:
        """Drive Amazon's own 'Deliver to' dialog, like a shopper would."""
        selectors = [
            "#nav-global-location-popover-link",
            "#glow-ingress-line2",
            "[data-action='GLOW_HZ_SWITCH']",
        ]
        opened = False
        for selector in selectors:
            try:
                page.click(selector, timeout=5000)
                opened = True
                break
            except Exception:  # noqa: BLE001 - try the next selector
                continue
        if not opened:
            return False, "could not open the location dialog"
        try:
            page.wait_for_selector("#GLUXZipInputSection input, input[name='zipCode']", timeout=6000)
            field = page.query_selector("#GLUXZipInputSection input") or page.query_selector(
                "input[name='zipCode']"
            )
            field.fill(self.config.zip_code)
            for label in ("Apply", "Done", "Go"):
                button = page.query_selector(f"button:has-text('{label}')")
                if button:
                    button.click()
                    break
            page.wait_for_timeout(2500)
            html = page.content()
            if self.config.zip_code in html:
                return True, "confirmed"
            return False, "zip not visible after the dialog closed"
        except Exception as exc:  # noqa: BLE001 - report and continue
            return False, f"dialog automation failed: {exc}"

    def close(self) -> None:
        for closer in (self._context, self._browser):
            try:
                if closer is not None:
                    closer.close()
            except Exception:  # noqa: BLE001 - best effort on shutdown
                pass
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:  # noqa: BLE001
                pass
        self._context = self._browser = self._playwright = None
