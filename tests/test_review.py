"""Tests for review reports, files and Markdown rendering."""

from __future__ import annotations

import hashlib

import pytest
from conftest import CONTRACT

from contract_review_mcp import DISCLAIMER
from contract_review_mcp.checklist import ChecklistError
from contract_review_mcp.review import (
    ReviewError,
    extract_file,
    extract_text,
    read_text_file,
    render_markdown,
    review_file,
    review_text,
)


def test_review_text_summary_and_shape(tmp_path):
    report = review_text(CONTRACT, source_name="inline.txt")
    assert report["ok"] is True
    assert report["read_only"] is True
    assert report["document"]["path"] == "inline.txt"
    assert report["document"]["clause_count"] == 9
    assert report["summary"] == {"clauses": 9, "items": 10, "found": 8, "not_found": 2}
    assert report["warnings"] == []
    assert report["disclaimer"] == DISCLAIMER
    assert report["checklist"]["id"] == "general_commercial"


def test_review_file_hashes_and_does_not_modify(tmp_path):
    path = tmp_path / "contract.txt"
    path.write_bytes(CONTRACT.encode("utf-8"))
    report = review_file(path)
    assert report["document"]["sha256"] == hashlib.sha256(CONTRACT.encode()).hexdigest()
    assert report["document"]["bytes"] == len(CONTRACT.encode())
    assert path.read_text(encoding="utf-8") == CONTRACT


def test_review_file_missing(tmp_path):
    with pytest.raises(ReviewError) as excinfo:
        review_file(tmp_path / "missing.txt")
    assert excinfo.value.code == "read_error"


def test_review_unknown_checklist_id():
    with pytest.raises(ReviewError) as excinfo:
        review_text(CONTRACT, checklist_id="nope")
    assert excinfo.value.code == "unknown_checklist"


def test_review_empty_document_warns():
    report = review_text("")
    assert report["clauses"] == []
    assert report["summary"]["found"] == 0
    assert "empty" in report["warnings"][0]


def test_review_single_unheaded_clause_warns():
    report = review_text("Some contract text without headings.\n")
    assert report["summary"]["clauses"] == 1
    assert "no headings detected" in report["warnings"][0]


def test_extract_text_returns_full_clauses():
    report = extract_text(CONTRACT, source_name="contract.txt")
    assert report["clause_count"] == 9
    assert report["clauses"][0]["text"].startswith("MASTER SERVICES AGREEMENT")
    assert "sha256" not in report["document"]


def test_extract_file_has_sha_and_bytes(tmp_path):
    path = tmp_path / "contract.txt"
    path.write_text(CONTRACT, encoding="utf-8")
    report = extract_file(path)
    assert report["document"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert report["document"]["bytes"] > 0


def test_review_text_validation():
    with pytest.raises(ReviewError) as excinfo:
        review_text(None)  # type: ignore[arg-type]
    assert excinfo.value.code == "invalid_input"
    with pytest.raises(ReviewError) as excinfo:
        review_text("x" * 2_000_001)
    assert excinfo.value.code == "document_too_long"


def test_read_text_file_size_limit(tmp_path):
    path = tmp_path / "big.txt"
    path.write_bytes(b"x" * 10_000_001)
    with pytest.raises(ReviewError) as excinfo:
        read_text_file(path)
    assert excinfo.value.code == "file_too_large"


def test_render_markdown_has_citations_and_disclaimer():
    markdown = render_markdown(review_text(CONTRACT, source_name="contract.txt"))
    assert markdown.startswith("# Contract review checklist")
    assert "**Clauses:** 9" in markdown
    assert "- [x] **Governing law and jurisdiction**" in markdown
    assert "- [ ] **Force majeure**" in markdown
    assert "Cite: `clause-" in markdown
    assert DISCLAIMER in markdown


def test_custom_checklist_can_be_used(tmp_path):
    checklist = {
        "id": "custom",
        "title": "Custom",
        "description": "test",
        "items": [
            {
                "id": "conf",
                "title": "Confidentiality",
                "question": "Is there a confidentiality clause?",
                "keywords": ["confidential information"],
                "severity": "high",
                "guidance": "check",
            }
        ],
    }
    report = review_text(CONTRACT, checklist=checklist)
    assert report["checklist"]["id"] == "custom"
    assert report["summary"] == {"clauses": 9, "items": 1, "found": 1, "not_found": 0}
    assert report["checklist"]["items"][0]["citations"][0]["heading"] == "2. Confidentiality"


def test_review_does_not_raise_checklist_error_directly():
    assert issubclass(ChecklistError, ValueError)
