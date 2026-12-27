"""Shared fixtures for the test suite."""

from __future__ import annotations

from pathlib import Path

CONTRACT = (Path(__file__).resolve().parent.parent / "evals" / "fixtures" / "contract.txt").read_text(
    encoding="utf-8"
)
