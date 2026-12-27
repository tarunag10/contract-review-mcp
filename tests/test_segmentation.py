"""Tests for clause segmentation and offsets."""

from __future__ import annotations

from conftest import CONTRACT

from contract_review_mcp.segmentation import clause_summaries, extract_clauses


def test_fixture_headings_are_detected():
    clauses = extract_clauses(CONTRACT)
    headings = [clause["heading"] for clause in clauses]
    assert headings[0] == "MASTER SERVICES AGREEMENT"
    assert "1. Term and Renewal" in headings
    assert "5. Governing Law" in headings
    assert len(clauses) == 9


def test_offsets_slice_the_source_exactly():
    clauses = extract_clauses(CONTRACT)
    for clause in clauses:
        assert CONTRACT[clause["start"] : clause["end"]] == clause["text"]
        assert clause["chars"] == clause["end"] - clause["start"]
    for first, second in zip(clauses, clauses[1:], strict=False):
        assert first["end"] <= second["start"]


def test_heading_body_belongs_to_clause():
    clauses = extract_clauses(CONTRACT)
    governing = next(c for c in clauses if c["heading"] == "5. Governing Law")
    assert "laws of England and Wales" in governing["text"]
    assert governing["line"] == 17


def test_preamble_before_first_heading():
    text = "Introductory recitals.\n\n1. Confidentiality\nKeep it secret.\n"
    clauses = extract_clauses(text)
    assert clauses[0]["id"] == "preamble"
    assert clauses[0]["heading"] == ""
    assert clauses[0]["text"] == "Introductory recitals."
    assert clauses[1]["id"] == "clause-1"
    assert clauses[1]["heading"] == "1. Confidentiality"


def test_markdown_headings():
    text = "# Agreement\n\n## Confidentiality\nKeep confidential information secret.\n"
    clauses = extract_clauses(text)
    assert [c["heading"] for c in clauses] == ["Agreement", "Confidentiality"]
    assert clauses[1]["start"] == text.index("## Confidentiality")


def test_no_headings_is_one_clause():
    text = "Just a body of text with no headings.\n"
    clauses = extract_clauses(text)
    assert len(clauses) == 1
    assert clauses[0]["id"] == "clause-1"
    assert clauses[0]["heading"] == ""
    assert clauses[0]["end"] == len(text.rstrip())


def test_empty_and_whitespace_text():
    assert extract_clauses("") == []
    assert extract_clauses("   \n\n") == []


def test_trailing_whitespace_is_trimmed_from_last_clause():
    text = "1. Clause\nBody text.\n\n\n"
    clauses = extract_clauses(text)
    assert clauses[-1]["end"] == len(text.rstrip())


def test_clause_summaries_hide_body_text():
    clauses = extract_clauses(CONTRACT)
    summaries = clause_summaries(clauses)
    assert set(summaries[0]) == {"id", "heading", "start", "end", "line", "chars"}
    assert len(summaries) == len(clauses)
