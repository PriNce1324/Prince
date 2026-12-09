"""Import-time dependency check with actionable error messages.

A raw ``ModuleNotFoundError: No module named 'bs4'`` traceback is unhelpful if
you skipped setup. This module raises a short, copy-pasteable explanation
instead, naming the *pip* package (which differs from the import name).
"""

from __future__ import annotations

import sys

# import name -> (pip package, what it is used for)
REQUIRED = {
    "bs4": ("beautifulsoup4", "HTML parsing"),
    "lxml": ("lxml", "fast HTML/XML parsing"),
    "openpyxl": ("openpyxl", "Excel workbook writing"),
    "yaml": ("PyYAML", "reading config.yaml"),
    "requests": ("requests", "HTTP downloads"),
}


def _missing() -> list:
    missing = []
    for module, (package, purpose) in REQUIRED.items():
        try:
            __import__(module)
        except ImportError:
            missing.append((module, package, purpose))
    return missing


def check_dependencies() -> None:
    """Exit with a clear message if any required package is missing."""
    missing = _missing()
    if not missing:
        return

    lines = [
        "",
        "=" * 70,
        "  Missing Python packages - the scraper cannot start yet.",
        "=" * 70,
        "",
        "  Not installed:",
    ]
    for module, package, purpose in missing:
        lines.append(f"    - {package:<18} (needed for {purpose})")
    lines += [
        "",
        "  Fix it with ONE of these:",
        "",
        "  [Recommended - Windows] double-click setup.bat, then use run.bat.",
        "",
        "  [Manual] install the requirements into the Python you are using:",
        f"      {sys.executable} -m pip install -r requirements.txt",
        "",
        "  If that says 'externally managed environment', use a virtualenv:",
        "      python -m venv .venv",
        "      .venv\\Scripts\\activate        (Windows)",
        "      source .venv/bin/activate      (macOS/Linux)",
        "      pip install -r requirements.txt",
        "",
        f"  Then re-run:  {sys.executable} -m amazon_catalog.cli --help",
        "",
        f"  Quick check that you are using the right Python: {sys.executable}",
        "=" * 70,
        "",
    ]
    sys.stderr.write("\n".join(lines))
    raise SystemExit(3)
