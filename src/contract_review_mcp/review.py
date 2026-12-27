"""Review report assembly, file loading and Markdown rendering."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from . import DISCLAIMER
from .checklist import (
    ChecklistError,
    evaluate_checklist,
    get_checklist,
    list_checklists,
    load_checklist,
)
from .segmentation import clause_summaries, extract_clauses

MAX_DOCUMENT_CHARS = 2_000_000
MAX_FILE_BYTES = 10_000_000


class ReviewError(ValueError):
    def __init__(self, code: str, message: str, details: list[str] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or []

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "details": self.details}


def read_text_file(path: str | Path) -> tuple[str, str, int]:
    """Return ``(text, sha256, byte_size)`` for a local UTF-8-ish text file."""
    source = Path(path)
    if not source.is_file():
        raise ReviewError("read_error", f"file not found: {source}")
    try:
        raw = source.read_bytes()
    except OSError as exc:
        raise ReviewError("read_error", f"could not read {source}: {exc}") from exc
    if len(raw) > MAX_FILE_BYTES:
        raise ReviewError(
            "file_too_large", f"{source} is {len(raw)} bytes; limit is {MAX_FILE_BYTES} bytes"
        )
    digest = hashlib.sha256(raw).hexdigest()
    return raw.decode("utf-8", errors="replace"), digest, len(raw)


def extract_text(text: str, *, source_name: str | None = None) -> dict[str, Any]:
    """Return all clauses with text and offsets (read-only)."""
    if not isinstance(text, str):
        raise ReviewError("invalid_input", "text must be a string")
    if len(text) > MAX_DOCUMENT_CHARS:
        raise ReviewError(
            "document_too_long", f"document exceeds {MAX_DOCUMENT_CHARS} characters"
        )
    clauses = extract_clauses(text)
    return {
        "ok": True,
        "read_only": True,
        "document": {
            "path": source_name,
            "chars": len(text),
            "clause_count": len(clauses),
        },
        "clause_count": len(clauses),
        "clauses": clauses,
        "disclaimer": DISCLAIMER,
    }


def extract_file(path: str | Path) -> dict[str, Any]:
    text, digest, size = read_text_file(path)
    report = extract_text(text, source_name=str(Path(path).resolve()))
    report["document"].update({"sha256": digest, "bytes": size})
    return report


def review_text(
    text: str,
    *,
    source_name: str | None = None,
    checklist_id: str = "general_commercial",
    checklist: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Review plain text against a checklist; never modifies the input."""
    if not isinstance(text, str):
        raise ReviewError("invalid_input", "text must be a string")
    if len(text) > MAX_DOCUMENT_CHARS:
        raise ReviewError(
            "document_too_long", f"document exceeds {MAX_DOCUMENT_CHARS} characters"
        )
    if checklist is None:
        try:
            checklist = get_checklist(checklist_id)
        except ChecklistError as exc:
            raise ReviewError(exc.code, exc.message, exc.details) from exc
    clauses = extract_clauses(text)
    evaluation = evaluate_checklist(clauses, checklist)
    items = evaluation["items"]
    found = sum(1 for item in items if item["status"] == "found")
    warnings: list[str] = []
    if not clauses:
        warnings.append("document is empty or whitespace only")
    elif len(clauses) == 1 and not clauses[0]["heading"]:
        warnings.append("no headings detected; the whole document is one clause")
    return {
        "ok": True,
        "read_only": True,
        "document": {
            "path": source_name,
            "chars": len(text),
            "clause_count": len(clauses),
            "sha256": None,
        },
        "clauses": clause_summaries(clauses),
        "checklist": evaluation,
        "summary": {
            "clauses": len(clauses),
            "items": len(items),
            "found": found,
            "not_found": len(items) - found,
        },
        "warnings": warnings,
        "disclaimer": DISCLAIMER,
    }


def review_file(
    path: str | Path,
    *,
    checklist_id: str = "general_commercial",
    checklist: dict[str, Any] | None = None,
) -> dict[str, Any]:
    text, digest, size = read_text_file(path)
    report = review_text(
        text,
        source_name=str(Path(path).resolve()),
        checklist_id=checklist_id,
        checklist=checklist,
    )
    report["document"].update({"sha256": digest, "bytes": size})
    return report


def render_markdown(report: dict[str, Any]) -> str:
    """Render a review report as a compact, readable Markdown note."""
    doc = report["document"]
    summary = report["summary"]
    lines = [
        "# Contract review checklist",
        "",
        f"- **Source:** {doc.get('path') or '(inline text)'}",
        f"- **SHA-256:** {doc.get('sha256') or '(not computed)'}",
        f"- **Clauses:** {doc['clause_count']} | **Checklist items:** {summary['items']} "
        f"| **Found:** {summary['found']} | **Not found:** {summary['not_found']}",
        f"- **Checklist:** {report['checklist']['title']} (`{report['checklist']['id']}`)",
        "",
    ]
    for warning in report.get("warnings", []):
        lines.append(f"> Warning: {warning}")
    if report.get("warnings"):
        lines.append("")
    lines += ["## Findings", ""]
    for item in report["checklist"]["items"]:
        marker = "x" if item["status"] == "found" else " "
        lines.append(f"- [{marker}] **{item['title']}** ({item['severity']}, {item['status']})")
        lines.append(f"  - Question: {item['question']}")
        if item["citations"]:
            for citation in item["citations"]:
                heading = citation["heading"] or "(no heading)"
                lines.append(
                    f"  - Cite: `{citation['clause_id']}` [{citation['start']}:{citation['end']}] "
                    f"line {citation['line']} ({heading}; {citation['confidence']} match) - "
                    f"\"{citation['excerpt']}\""
                )
            if item["citation_count"] > len(item["citations"]):
                lines.append(f"  - (+{item['citation_count'] - len(item['citations'])} more citations)")
        else:
            lines.append("  - No keyword match; verify manually.")
    lines += ["", "---", "", report["disclaimer"]]
    return "\n".join(lines) + "\n"


__all__ = [
    "ChecklistError",
    "ReviewError",
    "extract_file",
    "extract_text",
    "list_checklists",
    "load_checklist",
    "read_text_file",
    "render_markdown",
    "review_file",
    "review_text",
]
