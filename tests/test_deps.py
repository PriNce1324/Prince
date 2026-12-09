"""The missing-dependency guard must give instructions, not a traceback."""

from __future__ import annotations

import subprocess
import sys

ROOT = "/home/user/Prince"


def test_guard_reports_missing_packages(monkeypatch):
    """Simulate a fresh machine: no bs4/yaml/openpyxl importable."""
    from amazon_catalog import _deps

    real_import = __builtins__["__import__"] if isinstance(__builtins__, dict) else __import__

    def fake_import(name, *args, **kwargs):
        if name in {"bs4", "lxml", "openpyxl", "yaml", "requests"}:
            raise ImportError(f"No module named {name!r}")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", fake_import)
    try:
        _deps.check_dependencies()
    except SystemExit as exc:
        assert exc.code == 3
    else:  # pragma: no cover - the guard should always exit
        raise AssertionError("expected SystemExit(3)")


def test_guard_passes_when_everything_is_installed():
    from amazon_catalog import _deps

    assert _deps._missing() == []
    _deps.check_dependencies()  # must not raise


def test_cli_module_imports_after_guard():
    """The real CLI must still import cleanly when deps are present."""
    result = subprocess.run(
        [sys.executable, "-c", "import amazon_catalog.cli; print('ok')"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout
