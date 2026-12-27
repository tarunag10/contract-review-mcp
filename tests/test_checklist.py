"""Tests for checklist evaluation, custom checklists and citations."""

from __future__ import annotations

import json

import pytest
from conftest import CONTRACT

from contract_review_mcp.checklist import (
    MAX_CITATIONS_PER_ITEM,
    ChecklistError,
    evaluate_checklist,
    get_checklist,
    list_checklists,
    load_checklist,
)
from contract_review_mcp.segmentation import extract_clauses


def test_bundled_checklists_listed():
    listed = list_checklists()
    assert listed == [{"id": "general_commercial", "title": get_checklist("general_commercial")["title"]}]


def test_unknown_checklist_raises():
    with pytest.raises(ChecklistError) as excinfo:
        get_checklist("nope")
    assert excinfo.value.code == "unknown_checklist"
    assert "available: general_commercial" in excinfo.value.details[0]


def test_fixture_evaluation_statuses():
    clauses = extract_clauses(CONTRACT)
    result = evaluate_checklist(clauses, get_checklist("general_commercial"))
    statuses = {item["id"]: item["status"] for item in result["items"]}
    assert statuses["governing_law"] == "found"
    assert statuses["confidentiality"] == "found"
    assert statuses["termination"] == "found"
    assert statuses["notices"] == "found"
    assert statuses["force_majeure"] == "not_found"
    assert statuses["entire_agreement"] == "not_found"
    assert sum(1 for value in statuses.values() if value == "found") == 8


def test_citations_point_at_real_text():
    clauses = extract_clauses(CONTRACT)
    result = evaluate_checklist(clauses, get_checklist("general_commercial"))
    for item in result["items"]:
        for citation in item["citations"]:
            assert CONTRACT[citation["start"] : citation["end"]] == next(
                c["text"] for c in clauses if c["id"] == citation["clause_id"]
            )
            assert citation["excerpt"]
            assert citation["confidence"] in ("heading", "body")


def test_heading_match_confidence():
    clauses = extract_clauses(CONTRACT)
    result = evaluate_checklist(clauses, get_checklist("general_commercial"))
    confidentiality = next(item for item in result["items"] if item["id"] == "confidentiality")
    assert confidentiality["citations"][0]["confidence"] == "heading"
    assert confidentiality["citations"][0]["heading"] == "2. Confidentiality"


def test_body_only_match_confidence():
    text = "1. Miscellaneous\nWe agree to a cap on damages and an indemnity.\n"
    clauses = extract_clauses(text)
    result = evaluate_checklist(clauses, get_checklist("general_commercial"))
    liability = next(item for item in result["items"] if item["id"] == "liability")
    assert liability["status"] == "found"
    assert liability["citations"][0]["confidence"] == "body"


def test_citations_are_capped_but_counted():
    body = "Confidentiality\nKeep confidential information secret.\n\n"
    text = "".join(f"{index}. Clause\n{body}" for index in range(1, 8))
    clauses = extract_clauses(text)
    result = evaluate_checklist(clauses, get_checklist("general_commercial"))
    confidentiality = next(item for item in result["items"] if item["id"] == "confidentiality")
    assert confidentiality["citation_count"] == 7
    assert len(confidentiality["citations"]) == MAX_CITATIONS_PER_ITEM


def test_not_found_note_says_verify_manually():
    result = evaluate_checklist([], get_checklist("general_commercial"))
    for item in result["items"]:
        assert item["status"] == "not_found"
        assert "verify manually" in item["note"].lower() or "confirm absence" in item["note"].lower()


def test_load_custom_checklist(tmp_path):
    path = tmp_path / "checklist.json"
    path.write_text(
        json.dumps(
            {
                "id": "custom_nda",
                "title": "Custom NDA checklist",
                "items": [
                    {
                        "id": "non_solicit",
                        "title": "Non-solicitation",
                        "keywords": ["non-solicitation", "solicit"],
                        "severity": "medium",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    checklist = load_checklist(path)
    assert checklist["id"] == "custom_nda"
    assert checklist["items"][0]["severity"] == "medium"
    result = evaluate_checklist(extract_clauses("1. Non-Solicitation\nDo not solicit staff.\n"), checklist)
    assert result["items"][0]["status"] == "found"


def test_load_custom_checklist_errors(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ChecklistError) as excinfo:
        load_checklist(bad)
    assert excinfo.value.code == "invalid_checklist"

    missing = tmp_path / "missing.json"
    with pytest.raises(ChecklistError) as excinfo:
        load_checklist(missing)
    assert excinfo.value.code == "read_error"

    invalid = tmp_path / "invalid.json"
    invalid.write_text(
        json.dumps({"id": "", "title": "", "items": [{"id": "a", "title": "", "keywords": []}]}),
        encoding="utf-8",
    )
    with pytest.raises(ChecklistError) as excinfo:
        load_checklist(invalid)
    assert excinfo.value.code == "invalid_checklist"
    assert any("items[0].keywords" in detail for detail in excinfo.value.details)

    duplicate = tmp_path / "dup.json"
    duplicate.write_text(
        json.dumps(
            {
                "id": "dup",
                "title": "Dup",
                "items": [
                    {"id": "a", "title": "A", "keywords": ["x"], "severity": "high"},
                    {"id": "a", "title": "B", "keywords": ["y"]},
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ChecklistError) as excinfo:
        load_checklist(duplicate)
    assert any("duplicate" in detail for detail in excinfo.value.details)

    non_object = tmp_path / "list.json"
    non_object.write_text("[]", encoding="utf-8")
    with pytest.raises(ChecklistError) as excinfo:
        load_checklist(non_object)
    assert excinfo.value.code == "invalid_checklist"
