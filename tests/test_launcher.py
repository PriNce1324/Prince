"""Tests for the from-any-directory launcher (run.py)."""

from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN_PY = os.path.join(ROOT, "run.py")


def test_run_py_works_from_another_directory(tmp_path):
    """The classic Windows failure: running python from Downloads, not the repo."""
    output = tmp_path / "outside.xlsx"
    result = subprocess.run(
        [
            sys.executable,
            RUN_PY,
            "--demo",
            "--tag",
            "demo-20",
            "--limit",
            "2",
            "--categories",
            "Electronics",
            "--output",
            str(output),
        ],
        cwd=str(tmp_path),  # deliberately NOT the project root
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "PYTHONPATH": ""},
    )
    assert result.returncode == 0, result.stderr
    assert output.exists()
    assert "Demo catalog written" in result.stdout


def test_run_py_exposes_cli_help():
    result = subprocess.run(
        [sys.executable, RUN_PY, "--help"],
        cwd=os.path.dirname(RUN_PY),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0
    assert "--affiliate-tag" not in result.stdout  # flags are --tag
    assert "--tag" in result.stdout
    assert "--demo" in result.stdout
