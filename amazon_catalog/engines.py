"""Pick the scraping engine requested by the configuration."""

from __future__ import annotations

from .config import ScriptConfig


def create_fetcher(config: ScriptConfig, logger):
    """Return a fetcher (requests or browser) matching ``config.engine``."""
    if config.engine == "browser":
        from .browser import BrowserFetcher

        return BrowserFetcher(config, logger)

    from .net import HttpFetcher

    if config.engine == "auto":
        try:
            import playwright  # noqa: F401

            return BrowserFetcher(config, logger)
        except ImportError:
            logger.warning(
                "engine=auto but Playwright is not installed; falling back to requests."
            )
    return HttpFetcher(config, logger)
