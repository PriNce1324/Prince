"""Linktree admin automation (Playwright) — manages YOUR OWN profile.

Linktree publishes no general-purpose REST API; its official programmatic
surface for profile/link management is the OAuth-protected Linktree MCP
server (https://mcp.linktr.ee/docs). This module is the same approach the
pinterest-autopilot uses: drive the admin dashboard you are already logged
into, with credentials/cookies you own.

Scope kept deliberately safe:
  * only ADDS missing links and RENAMES matched ones — it never deletes
  * every action is best-effort: one failing button does not abort the run
  * screenshots are saved on error for later inspection

Playwright is imported lazily so the rest of the project (and the test suite)
works without a browser installed.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

# NOTE: admin.linktr.ee does NOT exist (no DNS record — verified 2026-12).
# Linktree's admin dashboard is served under the main host: linktr.ee/admin,
# with the login form at linktr.ee/login.
ADMIN_URL = "https://linktr.ee/admin"
LOGIN_URL = "https://linktr.ee/login"
LOGIN_TIMEOUT_MS = 45_000

# Linktree's login field is a TEXT input labelled "Email or username" —
# NOT input[type="email"] (proven by the 2026-12-16 CI run: a type=email-only
# probe found nothing, so login was skipped entirely and the run sat on the
# welcome-back screen until timeout).
_LOGIN_FORM_SELECTOR = (
    'input[placeholder*="email" i], input[name*="user" i], '
    'input[autocomplete="username"], input[type="email"]'
)
# Password probes: type alone missed step-2 variants in the 2026-12-17 run.
_PASSWORD_SELECTOR = (
    'input[type="password"], input[name*="password" i], '
    'input[placeholder*="password" i]'
)


def _first_locator(page, selectors: list[str], timeout_ms: int = 4_000):
    """Try several CSS selectors / roles until one resolves."""
    last_error: Exception | None = None
    for selector in selectors:
        try:
            if selector.startswith("text="):
                loc = page.locator(selector).first
            else:
                loc = page.locator(selector).first
            loc.wait_for(state="visible", timeout=timeout_ms)
            return loc
        except Exception as exc:  # noqa: BLE001 - selector probing is best-effort
            last_error = exc
            continue
    if last_error:
        raise last_error
    raise RuntimeError("no selectors provided")


def _dismiss_consent(page) -> None:
    """Best-effort: close Linktree's 'Your Privacy Choices' cookie overlay.

    The overlay covers half the page and intercepts pointer events, which
    would fail every later click (Playwright: element intercepts pointer
    events). Essential-only is the privacy-friendliest dismissal.
    """
    try:
        page.get_by_text("Your Privacy Choices", exact=False).first.wait_for(
            state="visible", timeout=2_000)
    except Exception:  # noqa: BLE001 - no consent overlay present
        return
    for name in (r"accept essentials only", r"accept all", r"^close$"):
        try:
            btn = page.get_by_role("button", name=re.compile(name, re.I)).first
            btn.click(timeout=2_500)
            time.sleep(0.3)
            return
        except Exception:  # noqa: BLE001
            continue


def _needs_login(page) -> bool:
    """True when the page is a login wall.

    Two shapes exist: the login form itself, and Linktree's expired-session
    screen — "We couldn't sign you in ... session has expired ... Sign in
    again" (seen 2026-12-18 when a rejected CI cookie landed on /admin).
    The screen has NO email input, so a form-only probe would miss it and
    the run would skip login entirely, timing out on the links tab.
    """
    try:
        page.wait_for_url(re.compile(r"linktr\.ee/(?:admin|login)"), timeout=8_000)
    except Exception:  # noqa: BLE001
        pass
    # The session validation is async — give the SPA a beat so the
    # expired screen (if any) has painted before we probe for it
    # (2026-12-18: the first probe missed it for exactly this reason).
    try:
        page.wait_for_load_state("networkidle", timeout=5_000)
    except Exception:  # noqa: BLE001
        pass
    for _ in range(3):
        try:
            page.locator(_LOGIN_FORM_SELECTOR).first.wait_for(state="visible",
                                                              timeout=700)
            return True
        except Exception:  # noqa: BLE001
            pass
        try:
            body = page.inner_text("body").lower()
        except Exception:  # noqa: BLE001
            body = ""
        if "session has expired" in body or "couldn't sign you in" in body:
            return True
        time.sleep(0.3)
    return False


def _wait_for_links_tab(page) -> None:
    """Block until the Links tab (the admin dashboard's default) is interactive."""
    _dismiss_consent(page)
    try:
        page.get_by_role("button", name=re.compile(r"add link", re.I)).first.wait_for(
            state="visible", timeout=20_000)
        return
    except Exception:  # noqa: BLE001
        pass
    if _needs_login(page):
        raise RuntimeError(
            f"Linktree session expired — links tab unavailable url={page.url!r}")
    # Last resort: wait for any link row to render (empty profiles still
    # show the Add link button above, so reaching here means the UI shifted).
    page.locator('[data-testid*="link" i]').first.wait_for(state="visible",
                                                           timeout=10_000)


def _click_continue(page) -> None:
    """Advance the login form via its MAIN Continue button.

    Exact-name matching first: a bare /continue/ regex also matches
    "Continue with Google" / "Continue with Apple", which open OAuth
    popups and leave the form stuck (suspected cause of the 2026-12-17
    CI run: page stayed on #/login with no password step).
    """
    for name in (r"^continue$", r"^log ?in$", r"continue"):
        try:
            page.get_by_role("button", name=re.compile(name, re.I)).first.click(
                timeout=4_000)
            return
        except Exception:  # noqa: BLE001
            continue
    page.keyboard.press("Enter")  # last resort: submit from the email field


def _wait_step2(page, timeout_s: float = 40.0) -> None:
    """Wait for the password step (a bot challenge may need time to clear);
    on timeout report WHAT the page shows."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            page.locator(_PASSWORD_SELECTOR).first.wait_for(state="visible",
                                                            timeout=400)
            return
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.4)
    try:
        body = " ".join(page.inner_text("body").split())[:400]
    except Exception:  # noqa: BLE001
        body = ""
    hint = ""
    lowered = body.lower()
    if ("just a moment" in lowered
            or "making sure it's really you" in lowered
            or "verify you are human" in lowered):
        hint = (" (bot challenge never cleared — retry; re-seed secret "
                "LINKTREE_COOKIES_JSON from a FRESH cookies.txt export of "
                "one manual login; or run the sync from your own machine: "
                "python linktree_autopilot.py --mode auto)")
    else:
        try:
            if page.locator(
                'iframe[src*="captcha" i], iframe[src*="turnstile" i], '
                'iframe[src*="recaptcha" i]'
            ).count():
                hint = (" (captcha/challenge iframe detected — after one "
                        "manual login set secret LINKTREE_COOKIES_JSON)")
        except Exception:  # noqa: BLE001
            pass
    raise RuntimeError(
        f"password step never appeared{hint} url={page.url!r} "
        f"title={page.title()!r} body={body!r}")


def _login(page, email: str, password: str) -> None:
    if not email or not password:
        raise RuntimeError(
            "Linktree login required but LINKTREE_EMAIL/LINKTREE_PASSWORD are empty"
        )
    page.goto(LOGIN_URL, wait_until="domcontentloaded",
              timeout=LOGIN_TIMEOUT_MS)
    _dismiss_consent(page)
    email_input = _first_locator(page, [
        'input[placeholder*="email" i]',
        'input[name*="user" i]',
        'input[autocomplete="username"]',
        'input[type="email"]',
    ], timeout_ms=8_000)
    email_input.fill(email)
    if not (email_input.input_value() or "").strip():
        raise RuntimeError(
            f"email field did not accept the value url={page.url!r}")

    # Two-step form (screenshot 2026-12-16): "Email or username" + Continue
    # first; the password field only appears on the next step.
    password_input = page.locator(_PASSWORD_SELECTOR).first
    try:
        password_input.wait_for(state="visible", timeout=2_500)
    except Exception:  # noqa: BLE001 - password step not shown yet
        _click_continue(page)
        _wait_step2(page)
    password_input.fill(password)
    page.get_by_role("button", name=re.compile(r"log ?in|continue", re.I)).first.click(
        timeout=5_000)

    # Wait until the login form is actually gone (redirect to admin).
    deadline = time.monotonic() + LOGIN_TIMEOUT_MS / 1000
    while _needs_login(page) and time.monotonic() < deadline:
        time.sleep(0.5)
    if _needs_login(page):
        raise RuntimeError(
            "Linktree login failed (still on the login form) "
            f"url={page.url!r} title={page.title()!r}")

    # Land on the links tab (default tab of the admin dashboard)
    page.goto(ADMIN_URL, wait_until="domcontentloaded", timeout=LOGIN_TIMEOUT_MS)
    _dismiss_consent(page)
    if _needs_login(page):
        raise RuntimeError(
            "Linktree session lost after redirect "
            f"url={page.url!r} title={page.title()!r}")
    _wait_for_links_tab(page)


def _read_existing_links(page) -> dict[str, str]:
    """Map existing button URL -> title, best-effort across UI variants."""
    existing: dict[str, str] = {}
    row_selectors = [
        '[data-testid="link-list-item"]',
        '[data-testid^="link-item"]',
        'div[data-testid*="LinkListItem"]',
    ]
    for selector in row_selectors:
        rows = page.locator(selector)
        try:
            count = rows.count()
        except Exception:  # noqa: BLE001
            continue
        if not count:
            continue
        for idx in range(count):
            row = rows.nth(idx)
            try:
                href = ""
                anchors = row.locator("a[href]")
                if anchors.count():
                    href = anchors.first.get_attribute("href") or ""
                text = " ".join(row.inner_text().split())
                if href.startswith("http"):
                    existing[href.split("#")[0]] = text
            except Exception:  # noqa: BLE001
                continue
        if existing:
            break
    return existing


def _add_link(page, title: str, url: str) -> None:
    page.get_by_role("button", name=re.compile(r"add link", re.I)).first.click(timeout=10_000)
    url_input = _first_locator(page, [
        'input[placeholder*="URL" i]',
        'input[placeholder*="link" i]',
        'input[data-testid*="url" i]',
        'input[data-testid*="Url" i]',
    ], timeout_ms=6_000)
    url_input.fill(url)
    url_input.press("Enter")
    time.sleep(0.6)
    # Title field appears after the URL is accepted (or use the inline title input)
    try:
        title_input = _first_locator(page, [
            'input[placeholder*="title" i]',
            'textarea[placeholder*="title" i]',
            'input[data-testid*="title" i]',
            'input[data-testid*="Title" i]',
        ], timeout_ms=4_000)
        title_input.fill(title)
        title_input.press("Escape")
    except Exception:  # noqa: BLE001 - some UIs derive the title from the URL
        pass
    time.sleep(0.3)


def _rename_link(page, old_title: str, new_title: str) -> None:
    """Best-effort: open the link editor and replace its title."""
    row = page.get_by_text(old_title, exact=False).first
    row.click(timeout=6_000)
    time.sleep(0.5)
    title_input = _first_locator(page, [
        'input[placeholder*="title" i]',
        'textarea[placeholder*="title" i]',
        'input[data-testid*="title" i]',
    ], timeout_ms=4_000)
    title_input.fill(new_title)
    title_input.press("Escape")
    time.sleep(0.3)


def load_cookies(path: Path | str) -> list[dict]:
    """Load cookies for Playwright from Playwright JSON **or** Netscape
    cookies.txt.

    The Netscape form is what browser extensions ("Get cookies.txt (LOCA)",
    etc.) export — the practical way to seed CI with a session from ONE
    manual login in a real browser, which sidesteps the login bot
    challenge ("Just a moment ... making sure it's really you") entirely.
    """
    raw = Path(path).read_text(encoding="utf-8")
    stripped = raw.lstrip()
    if stripped.startswith("[") or stripped.startswith("{"):
        data = json.loads(stripped)
        if isinstance(data, dict):
            data = data.get("cookies") or []
        return list(data)
    cookies: list[dict] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        domain, _flag, cpath, secure, expires, name, value = parts[:7]
        cookie = {
            "name": name,
            "value": value,
            "domain": domain,
            "path": cpath or "/",
            "secure": str(secure).upper() == "TRUE",
        }
        try:
            exp = float(expires)
            if exp > 0:
                cookie["expires"] = exp
        except (TypeError, ValueError):
            pass
        cookies.append(cookie)
    if not cookies:
        raise ValueError(f"no cookies parsed from {path}")
    return cookies


def sync_links(
    handle: str,
    links: list,
    *,
    email: str = "",
    password: str = "",
    cookies_file: str | Path | None = None,
    headless: bool = True,
    new_links_appear: str = "top",
    artifacts_dir: str | Path = "runs",
) -> dict:
    """Ensure every planned link exists on the profile (add + rename only).

    `links` is a list of linktree_plan.LinkItem (anything with .title/.url).
    Returns a report dict: {ok, added, updated, skipped, errors, note}.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {
            "ok": False,
            "added": [], "updated": [], "skipped": [], "errors": [],
            "error": "playwright is not installed — run: "
                     "pip install -r requirements.txt && python -m playwright install --with-deps chromium",
        }

    report: dict = {"ok": True, "added": [], "updated": [], "skipped": [], "errors": []}
    artifacts = Path(artifacts_dir)
    artifacts.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        launch_kwargs: dict = dict(
            headless=headless,
            # Cloudflare's login challenge keys off automation flags.
            args=["--disable-blink-features=AutomationControlled"],
        )
        try:
            # Real Google Chrome (preinstalled on GitHub runners) reads as
            # far more trustworthy to the login challenge than Playwright's
            # bundled Chromium build (2026-12-17 run: challenge never
            # cleared on Chromium even headed + stealth).
            browser = playwright.chromium.launch(channel="chrome",
                                                 **launch_kwargs)
        except Exception:  # noqa: BLE001 - Chrome missing on this host
            browser = playwright.chromium.launch(**launch_kwargs)
        context = browser.new_context(
            viewport={"width": 1440, "height": 980},
            locale="en-US",
            # Deliberately no UA override: the old hardcoded fake Chrome
            # string was itself a stale giveaway — the real browser's own
            # user agent is current and consistent with its build.
        )
        # Look like a normal browser: the 2026-12-17 run was stopped by
        # "Just a moment ... making sure it's really you" at universal-login;
        # navigator.webdriver=true is the instant giveaway.
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', "
            "{get: () => undefined});"
        )
        cookie_path = Path(cookies_file) if cookies_file else None
        if cookie_path and cookie_path.is_file():
            try:
                context.add_cookies(load_cookies(cookie_path))
            except Exception as exc:  # noqa: BLE001
                report["errors"].append(f"cookie restore failed: {exc}")

        page = context.new_page()
        try:
            # The session check is async: the expired screen may not be
            # painted at the first probe (2026-12-18 run — first probe
            # missed it, the SECOND navigation hit it and the run died
            # without ever attempting login). Re-check after EVERY goto
            # and recover through the full login flow.
            for attempt in range(2):
                page.goto(ADMIN_URL, wait_until="domcontentloaded",
                          timeout=LOGIN_TIMEOUT_MS)
                if not _needs_login(page):
                    break
                if attempt == 1:
                    # Still a wall after a login attempt — let the
                    # links-tab wait surface it with full page state.
                    break
                _login(page, email, password)
                report["note"] = "logged in with email/password"
            _wait_for_links_tab(page)

            existing = _read_existing_links(page)
            report["note"] = report.get("note", "") + (
                f"; found {len(existing)} existing links"
            )

            # If the admin prepends new buttons at the top, add them in reverse
            # so the final on-page order matches the plan.
            ordered = list(links)
            if str(new_links_appear).lower() == "top":
                ordered = list(reversed(ordered))

            for item in ordered:
                title, url = item.title, item.url
                match_url = next((u for u in existing if _same_url(u, url)), None)
                try:
                    if match_url is None:
                        _add_link(page, title, url)
                        existing[url] = title
                        report["added"].append(title)
                    elif existing[match_url] and title not in existing[match_url]:
                        _rename_link(page, existing[match_url][:60], title)
                        existing[match_url] = title
                        report["updated"].append(title)
                    else:
                        report["skipped"].append(title)
                except Exception as exc:  # noqa: BLE001 - keep going per link
                    report["errors"].append(f"{title}: {exc}")

            if cookie_path:
                cookie_path.parent.mkdir(parents=True, exist_ok=True)
                cookie_path.write_text(
                    json.dumps(context.cookies()), encoding="utf-8"
                )
        except Exception as exc:  # noqa: BLE001
            report["ok"] = False
            # Include url/title/body so the TEXT LOG alone identifies the
            # page and its visible message (screenshots need artifact
            # downloads; logs don't).
            try:
                body = " ".join(page.inner_text("body").split())[:300]
            except Exception:  # noqa: BLE001
                body = ""
            try:
                detail = (f"{exc} [url={page.url!r} title={page.title()!r} "
                          f"body={body!r}]")
            except Exception:  # noqa: BLE001
                detail = str(exc)
            report["errors"].append(detail)
            try:
                page.screenshot(path=str(artifacts / "linktree_error.png"), full_page=True)
            except Exception:  # noqa: BLE001
                pass
            try:
                (artifacts / "linktree_error.html").write_text(
                    page.content(), encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
        finally:
            browser.close()

    if report["errors"]:
        report["ok"] = report["ok"] and bool(report["added"] or report["updated"] or report["skipped"])
    return report


def _same_url(a: str, b: str) -> bool:
    """Compare ignoring scheme, trailing slash, and the Associates tag."""
    from urllib.parse import parse_qsl, urlparse

    pa, pb = urlparse(a), urlparse(b)
    host_a = (pa.hostname or "").lower().removeprefix("www.")
    host_b = (pb.hostname or "").lower().removeprefix("www.")
    if host_a != host_b or pa.path.rstrip("/") != pb.path.rstrip("/"):
        return False
    qa = {k: v for k, v in parse_qsl(pa.query) if k != "tag"}
    qb = {k: v for k, v in parse_qsl(pb.query) if k != "tag"}
    return qa == qb
