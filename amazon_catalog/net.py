"""HTTP layer: sessions, throttling, retries, ZIP/location priming, bot walls."""

from __future__ import annotations

import random
import re
import threading
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import requests

from .config import ScriptConfig

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Fragments that reliably indicate an Amazon bot wall / captcha interstitial.
BLOCK_MARKERS = (
    "enter the characters you see below",
    "type the characters you see in this image",
    "api-services-support@amazon.com",
    "sorry, we just need to make sure you're not a robot",
    "robot check",
    "to discuss automated access to amazon data",
)

RETRY_STATUSES = {408, 425, 429, 500, 502, 503, 504}
GLOW_GET = (
    "/portal-migration/hz/glow/get-rendered-address-selections"
    "?deviceType=desktop&pageType=Gateway&storeContext=NoStoreName"
    "&actionSource=desktop-modal"
)


class ScrapeError(RuntimeError):
    """Base error for scraping problems."""


class BlockedError(ScrapeError):
    """Amazon served a captcha / robot page."""


class FetchError(ScrapeError):
    """The request failed after all retries."""


@dataclass
class FetchResult:
    status: int
    text: str
    url: str

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


def looks_blocked(status: int, text: str) -> bool:
    """True when the response is an Amazon captcha/robot wall."""
    lowered = (text or "")[:6000].lower()
    if any(marker in lowered for marker in BLOCK_MARKERS):
        return True
    if status in (403, 429):
        return True
    return status == 503 and "amazon" in lowered and len(lowered) < 2000


class HttpFetcher:
    """Thread-safe, polite HTTP client bound to one marketplace."""

    def __init__(self, config: ScriptConfig, logger, sleep=time.sleep):
        self.config = config
        self.log = logger
        self._sleep = sleep
        self._local = threading.local()
        self._lock = threading.Lock()
        self._last_request = 0.0
        self._cookies: List[Tuple[str, str, str]] = []  # (name, value, domain)
        self.base_url = f"https://{config.marketplace}"
        self.zip_confirmed = False
        self.zip_message = "not attempted"
        self._headers: Dict[str, str] = {
            "User-Agent": config.user_agent or DEFAULT_UA,
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,*/*;q=0.8"
            ),
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        }

    # -- session plumbing -----------------------------------------------------
    def _build_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update(self._headers)
        if self.config.cookies_file:
            self._load_cookies(session, self.config.cookies_file)
        for name, value, domain in self._cookies:
            session.cookies.set(name, value, domain=domain, path="/")
        if self.config.proxy_url:
            session.proxies.update(
                {"http": self.config.proxy_url, "https": self.config.proxy_url}
            )
        return session

    def _session(self) -> requests.Session:
        session = getattr(self._local, "session", None)
        if session is None:
            session = self._build_session()
            self._local.session = session
        return session

    @staticmethod
    def _load_cookies(session: requests.Session, path: str) -> None:
        session.cookies = requests.utils.cookiejar_from_dict({})
        try:
            with open(path, "r", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    parts = line.split("\t")
                    if len(parts) >= 7:
                        domain, _flag, cpath, _secure, _exp, name, value = parts[:7]
                        session.cookies.set(name, value, domain=domain, path=cpath)
        except OSError:
            pass

    def _throttle(self) -> None:
        with self._lock:
            now = time.monotonic()
            target = self.config.request_delay + random.uniform(0, 0.5)
            wait = target - (now - self._last_request)
            if wait > 0:
                self._sleep(wait)
            self._last_request = time.monotonic()

    # -- requests -------------------------------------------------------------
    def get(
        self,
        url: str,
        *,
        headers: Optional[Dict[str, str]] = None,
        allow_redirects: bool = True,
        raise_on_block: bool = True,
    ) -> FetchResult:
        last_error = "unknown error"
        for attempt in range(1, self.config.retries + 1):
            self._throttle()
            session = self._session()
            try:
                response = session.get(
                    url,
                    headers=headers,
                    timeout=self.config.timeout,
                    allow_redirects=allow_redirects,
                )
            except requests.RequestException as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                self._backoff(attempt)
                continue

            if looks_blocked(response.status_code, response.text):
                if raise_on_block:
                    raise BlockedError(
                        f"Amazon returned a bot wall (HTTP {response.status_code}) "
                        f"for {url}"
                    )
                return FetchResult(response.status_code, response.text, response.url)

            if response.status_code in RETRY_STATUSES:
                last_error = f"HTTP {response.status_code}"
                retry_after = response.headers.get("Retry-After")
                self._backoff(attempt, retry_after)
                continue

            if response.status_code >= 400:
                raise FetchError(f"HTTP {response.status_code} for {url}")

            return FetchResult(response.status_code, response.text, response.url)

        raise FetchError(f"Giving up on {url} after {self.config.retries} tries ({last_error})")

    def _backoff(self, attempt: int, retry_after: Optional[str] = None) -> None:
        delay = min(30.0, (2 ** (attempt - 1)) * 1.5)
        if retry_after:
            try:
                delay = max(delay, min(60.0, float(retry_after)))
            except ValueError:
                pass
        delay += random.uniform(0, 0.75)
        self.log.debug("retrying in %.1fs", delay)
        self._sleep(delay)

    # -- ZIP / delivery location ---------------------------------------------
    def prime(self) -> None:
        """Open the storefront, then try to set the delivery ZIP."""
        self.log.info("Opening %s ...", self.base_url)
        try:
            home = self.get(f"{self.base_url}/?language=en_US", raise_on_block=True)
        except BlockedError:
            self.zip_message = "blocked before the storefront loaded"
            raise

        token = self._extract_csrf(home.text)
        self._snapshot_cookies()
        ok, message = self._apply_zip(token)
        self.zip_confirmed = ok
        self.zip_message = message
        if ok:
            self.log.info("Delivery ZIP set to %s.", self.config.zip_code)
        else:
            self.log.warning(
                "Could not confirm delivery ZIP %s (%s). US prices are national, "
                "so the catalog is still usable, but double-check prices.",
                self.config.zip_code,
                message,
            )
        self._snapshot_cookies()

    @staticmethod
    def _extract_csrf(html: str) -> str:
        patterns = (
            r'"csrfToken"\s*:\s*"([^"]{16,})"',
            r"anti-csrftoken-a2z['\"]?\s*[:=]\s*['\"]([^'\"]{16,})",
            r'name="anti-csrftoken-a2z"\s+value="([^"]{16,})"',
        )
        for pattern in patterns:
            match = re.search(pattern, html or "")
            if match:
                return match.group(1)
        return ""

    def _apply_zip(self, token: str) -> Tuple[bool, str]:
        """Try the two known glow endpoints; verify by reading the location back."""
        payload = {
            "locationType": "LOCATION_INPUT",
            "zipCode": self.config.zip_code,
            "deviceType": "web",
            "storeContext": "generic",
            "pageType": "Gateway",
            "actionSource": "glow",
        }
        headers = {
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
            "anti-csrftoken-a2z": token,
            "Referer": f"{self.base_url}/",
        }
        json_headers = dict(headers)
        form_headers = {k: v for k, v in headers.items() if k != "Content-Type"}
        form_headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"

        endpoints = (
            ("/portal-migration/hz/glow/address-change?actionSource=glow", True),
            ("/gp/delivery/ajax/address-change.html", False),
        )
        for path, as_json in endpoints:
            try:
                response = self._session().post(
                    self.base_url + path,
                    json=payload if as_json else None,
                    data=None if as_json else payload,
                    headers=json_headers if as_json else form_headers,
                    timeout=self.config.timeout,
                )
            except requests.RequestException as exc:
                self.log.debug("ZIP endpoint %s failed: %s", path, exc)
                continue
            if response.status_code in (200, 204):
                self._snapshot_cookies()
                confirmed, detail = self._verify_zip()
                if confirmed:
                    return True, "confirmed"
                self.log.debug("ZIP endpoint %s answered but was not applied: %s", path, detail)
            else:
                self.log.debug("ZIP endpoint %s -> HTTP %s", path, response.status_code)
        return False, "Amazon rejected the location change (no signed-in session)"

    def _verify_zip(self) -> Tuple[bool, str]:
        try:
            response = self._session().get(
                self.base_url + GLOW_GET,
                headers={
                    "X-Requested-With": "XMLHttpRequest",
                    "Referer": f"{self.base_url}/",
                },
                timeout=self.config.timeout,
            )
        except requests.RequestException as exc:
            return False, f"verification request failed: {exc}"
        text = response.text or ""
        if self.config.zip_code in text:
            return True, "zip present in location response"
        return False, f"zip absent from location response (HTTP {response.status_code})"

    def _snapshot_cookies(self) -> None:
        jar = self._session().cookies
        self._cookies = [(c.name, c.value, c.domain) for c in jar if c.domain]
        self._local = threading.local()

    # -- helpers --------------------------------------------------------------
    def close(self) -> None:
        session = getattr(self._local, "session", None)
        if session is not None:
            session.close()
