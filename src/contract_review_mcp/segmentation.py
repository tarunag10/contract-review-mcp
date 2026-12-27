"""Clause segmentation for plain-text contracts.

Headings are detected heuristically from numbered lines, ALL-CAPS lines and
Markdown headings. Offsets are character positions in the original text, so
every clause can be cited back to the exact slice. This is a pattern for plain
text, not a layout-aware parser for PDF/DOCX.
"""

from __future__ import annotations

import re
from typing import Any

_NUMBERED = re.compile(
    r"^\s{0,6}(?:(?:clause|section|article|schedule|part)\s+)?"
    r"(\d+(?:\.\d+){0,3})[.)]?\s+(\S.{0,100})$",
    re.IGNORECASE,
)
_MARKDOWN = re.compile(r"^\s{0,3}#{1,4}\s+(.{1,100})$")
_CAPS = re.compile(r"^\s{0,6}[A-Z][A-Z0-9 &',()/.-]{2,58}\s*$")


def _is_heading(line: str) -> tuple[bool, str]:
    stripped = line.strip()
    if not stripped:
        return False, ""
    md = _MARKDOWN.match(line)
    if md:
        return True, md.group(1).strip()
    if len(stripped) <= 60 and stripped.isupper() and any(ch.isalpha() for ch in stripped):
        if _CAPS.match(line):
            return True, stripped
    numbered = _NUMBERED.match(line)
    if numbered:
        return True, stripped
    return False, ""


def _line_offsets(text: str) -> list[tuple[int, str]]:
    lines = text.splitlines(keepends=True)
    result: list[tuple[int, str]] = []
    offset = 0
    for line in lines:
        result.append((offset, line))
        offset += len(line)
    if not lines:  # empty text
        return []
    return result


def extract_clauses(text: str) -> list[dict[str, Any]]:
    """Split ``text`` into clauses with ``id``, ``heading``, ``start``, ``end``.

    A non-heading preamble before the first heading becomes the ``preamble``
    clause. Trailing whitespace of each clause is excluded from ``end`` so the
    slice is a clean citation.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not text.strip():
        return []

    lines = _line_offsets(text)
    starts: list[tuple[int, int, str]] = []  # (offset, line_number, heading)
    for index, (offset, line) in enumerate(lines):
        heading, label = _is_heading(line)
        if heading:
            starts.append((offset, index + 1, label))

    bounds: list[tuple[int, int, str, int]] = []  # (start, source_line, heading, line_number)
    has_headings = bool(starts)
    for i, (offset, line_number, label) in enumerate(starts):
        if i == 0 and offset > 0:
            bounds.append((0, 0, "", 1))
        bounds.append((offset, line_number, label, line_number))
    if not bounds:
        bounds.append((0, 0, "", 1))

    clauses: list[dict[str, Any]] = []
    clause_number = 0
    for i, (start, _source_line, label, line_number) in enumerate(bounds):
        next_start = bounds[i + 1][0] if i + 1 < len(bounds) else len(text)
        raw = text[start:next_start]
        trimmed = raw.rstrip()
        if not trimmed:
            continue
        end = start + len(trimmed)
        if has_headings and i == 0 and label == "":
            clause_id = "preamble"
        else:
            clause_number += 1
            clause_id = f"clause-{clause_number}"
        clauses.append(
            {
                "id": clause_id,
                "heading": label,
                "start": start,
                "end": end,
                "line": line_number,
                "chars": end - start,
                "text": text[start:end],
            }
        )
    return clauses


def clause_summaries(clauses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Clause metadata without the body text (useful for listings)."""
    return [
        {
            "id": clause["id"],
            "heading": clause["heading"],
            "start": clause["start"],
            "end": clause["end"],
            "line": clause["line"],
            "chars": clause["chars"],
        }
        for clause in clauses
    ]
