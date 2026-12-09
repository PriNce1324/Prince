#!/usr/bin/env python3
"""Run the Amazon catalog builder from anywhere.

Why this exists: ``python -m amazon_catalog.cli`` only works when your shell's
current directory is the project root (Python puts the current folder on the
import path, not the script's folder). This launcher switches to the project
root first, so this works from any directory, including on Windows:

    python C:\\path\\to\\project\\run.py --demo --tag demo-20 --limit 5

If you just double-click it or run ``python run.py`` inside the project folder,
it behaves exactly like ``python -m amazon_catalog.cli``.
"""

from __future__ import annotations

import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)

    # Run as if the user were standing in the project root, so config.yaml,
    # output/ and any relative --config/--output paths resolve predictably.
    try:
        os.chdir(PROJECT_ROOT)
    except OSError:
        pass

    from amazon_catalog.cli import main as cli_main

    return cli_main()


if __name__ == "__main__":
    sys.exit(main())
