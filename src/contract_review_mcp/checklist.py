"""Read-only checklist definitions and keyword evaluation with citations."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

MAX_CITATIONS_PER_ITEM = 5
SEVERITIES = ("high", "medium", "low")


class ChecklistError(ValueError):
    def __init__(self, code: str, message: str, details: list[str] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or []

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "details": self.details}


def _item(
    item_id: str,
    title: str,
    question: str,
    keywords: list[str],
    severity: str,
    guidance: str,
) -> dict[str, Any]:
    return {
        "id": item_id,
        "title": title,
        "question": question,
        "keywords": keywords,
        "severity": severity,
        "guidance": guidance,
    }


GENERAL_COMMERCIAL: dict[str, Any] = {
    "id": "general_commercial",
    "title": "General commercial contract checklist (starter)",
    "description": (
        "Common clause families in commercial agreements. Presence is found by "
        "keyword match only; completeness and acceptability need a reviewer."
    ),
    "items": [
        _item(
            "governing_law",
            "Governing law and jurisdiction",
            "Which law governs, and which courts or forum decide disputes?",
            ["governing law", "governed by", "laws of", "jurisdiction", "choice of law"],
            "high",
            "Confirm the law and forum are complete, consistent and match the deal.",
        ),
        _item(
            "term_renewal",
            "Term and renewal",
            "How long does the agreement last and how does it renew?",
            ["initial term", "term of", "renewal", "renew", "expiry", "expiration"],
            "medium",
            "Check start date, duration, renewal mechanics and any notice to cancel renewal.",
        ),
        _item(
            "termination",
            "Termination",
            "Who may terminate, on what notice, and for what events?",
            ["termination", "terminate", "termination for convenience", "notice period"],
            "medium",
            "Check termination rights, notice periods and consequences (survival, fees).",
        ),
        _item(
            "confidentiality",
            "Confidentiality",
            "What information is confidential, for how long, and what are the exceptions?",
            ["confidentiality", "confidential information", "non-disclosure", "nda"],
            "medium",
            "Check definition, obligations, exceptions, duration and permitted disclosures.",
        ),
        _item(
            "liability",
            "Liability and indemnities",
            "Is liability capped or excluded, and are there indemnities?",
            ["limitation of liability", "liability", "indemnity", "indemnify", "cap"],
            "high",
            "Check the cap, exclusions, carve-outs and any indemnity wording.",
        ),
        _item(
            "data_protection",
            "Data protection",
            "Is personal data processed and on what terms?",
            ["data protection", "personal data", "data processing", "processing", "gdpr"],
            "medium",
            "Check roles, processing terms, security and any data processing agreement.",
        ),
        _item(
            "assignment",
            "Assignment and change of control",
            "Can either party assign, and does a change of control matter?",
            ["assignment", "assign", "novation", "change of control"],
            "low",
            "Check whether consent is needed and whether change of control triggers rights.",
        ),
        _item(
            "notices",
            "Notices",
            "How must formal notices be given, and to which addresses?",
            ["notices", "notice", "address for service", "notice in writing"],
            "low",
            "Check addresses, method of delivery and deemed receipt.",
        ),
        _item(
            "force_majeure",
            "Force majeure",
            "Is there a force majeure clause and what events does it cover?",
            ["force majeure", "act of god", "events beyond reasonable control"],
            "low",
            "Check events, mitigation, notice, and termination after a long event.",
        ),
        _item(
            "entire_agreement",
            "Entire agreement and variation",
            "Is there an entire-agreement clause and how may the contract be varied?",
            ["entire agreement", "whole agreement", "supersedes", "variation", "amendment in writing"],
            "low",
            "Check the supersession wording, variation formalities and order of precedence.",
        ),
    ],
}

CHECKLISTS: dict[str, dict[str, Any]] = {"general_commercial": GENERAL_COMMERCIAL}


def list_checklists() -> list[dict[str, str]]:
    return [
        {"id": item["id"], "title": item["title"]}
        for item in sorted(CHECKLISTS.values(), key=lambda c: c["id"])
    ]


def get_checklist(checklist_id: str) -> dict[str, Any]:
    checklist = CHECKLISTS.get(checklist_id)
    if checklist is None:
        raise ChecklistError(
            "unknown_checklist",
            f"no checklist with id {checklist_id!r}",
            [f"available: {', '.join(sorted(CHECKLISTS))}"],
        )
    return checklist


def load_checklist(path: str | Path) -> dict[str, Any]:
    """Load a custom checklist JSON file: ``{id, title, items: [{id, title, keywords}]}``."""
    source = Path(path)
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ChecklistError("read_error", f"could not read checklist {source}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ChecklistError("invalid_checklist", f"checklist {source} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ChecklistError("invalid_checklist", "checklist must be a JSON object")
    checklist_id = data.get("id")
    title = data.get("title")
    items = data.get("items")
    errors: list[str] = []
    if not isinstance(checklist_id, str) or not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$", checklist_id):
        errors.append("id: use 1-64 chars from letters, digits, '_', '-', '.'")
    if not isinstance(title, str) or not title.strip():
        errors.append("title: must be a non-empty string")
    if not isinstance(items, list) or not items:
        errors.append("items: must be a non-empty list")
    parsed_items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(items if isinstance(items, list) else []):
        prefix = f"items[{index}]"
        if not isinstance(raw, dict):
            errors.append(f"{prefix}: must be an object")
            continue
        item_id = raw.get("id")
        item_title = raw.get("title")
        keywords = raw.get("keywords")
        if not isinstance(item_id, str) or not item_id:
            errors.append(f"{prefix}.id: required string")
        elif item_id in seen:
            errors.append(f"{prefix}.id: duplicate {item_id!r}")
        else:
            seen.add(item_id)
        if not isinstance(item_title, str) or not item_title.strip():
            errors.append(f"{prefix}.title: required string")
        if (
            not isinstance(keywords, list)
            or not keywords
            or not all(isinstance(word, str) and word.strip() for word in keywords)
        ):
            errors.append(f"{prefix}.keywords: non-empty list of strings required")
        severity = raw.get("severity", "medium")
        if severity not in SEVERITIES:
            errors.append(f"{prefix}.severity: must be one of {', '.join(SEVERITIES)}")
        if not errors:
            parsed_items.append(
                _item(
                    item_id,
                    item_title.strip(),
                    str(raw.get("question", f"Check the {item_title.strip()} clause.")),
                    [word.strip() for word in keywords],
                    severity,
                    str(raw.get("guidance", "Confirm the clause is complete and acceptable.")),
                )
            )
    if errors:
        raise ChecklistError("invalid_checklist", "invalid checklist definition", errors)
    return {
        "id": checklist_id,
        "title": title.strip(),
        "description": str(data.get("description", "Custom checklist")),
        "items": parsed_items,
    }


def _keyword_pattern(keywords: list[str]) -> re.Pattern[str]:
    alternatives = "|".join(re.escape(keyword.lower()) for keyword in keywords)
    return re.compile(r"(?<![a-z0-9])(?:" + alternatives + r")(?![a-z0-9])", re.IGNORECASE)


def _citation(clause: dict[str, Any], confidence: str) -> dict[str, Any]:
    excerpt = re.sub(r"\s+", " ", clause["text"]).strip()
    return {
        "clause_id": clause["id"],
        "heading": clause["heading"],
        "start": clause["start"],
        "end": clause["end"],
        "line": clause["line"],
        "confidence": confidence,
        "excerpt": excerpt[:240],
    }


def evaluate_clause(clause: dict[str, Any], keywords: list[str]) -> dict[str, Any] | None:
    """Match one clause; confidence is 'heading' when the heading matches."""
    pattern = _keyword_pattern(keywords)
    heading_match = bool(clause["heading"]) and bool(pattern.search(clause["heading"]))
    body_match = bool(pattern.search(clause["text"]))
    if not heading_match and not body_match:
        return None
    return _citation(clause, "heading" if heading_match else "body")


def evaluate_checklist(clauses: list[dict[str, Any]], checklist: dict[str, Any]) -> dict[str, Any]:
    """Evaluate every item; return findings with citations but no legal conclusions."""
    findings: list[dict[str, Any]] = []
    for item in checklist["items"]:
        citations: list[dict[str, Any]] = []
        for clause in clauses:
            citation = evaluate_clause(clause, item["keywords"])
            if citation is not None:
                citations.append(citation)
        total = len(citations)
        shown = citations[:MAX_CITATIONS_PER_ITEM]
        if total:
            status = "found"
            note = (
                "Keyword match only. Read the cited clause(s) and confirm it is complete "
                "and acceptable for this matter."
            )
        else:
            status = "not_found"
            note = "No keyword match found. Confirm absence manually; wording may differ."
        findings.append(
            {
                "id": item["id"],
                "title": item["title"],
                "question": item.get("question", f"Check the {item['title']} clause."),
                "severity": item.get("severity", "medium"),
                "guidance": item.get("guidance", "Confirm the clause is complete and acceptable."),
                "status": status,
                "citation_count": total,
                "citations": shown,
                "note": note,
            }
        )
    return {
        "id": checklist["id"],
        "title": checklist["title"],
        "description": checklist.get("description", ""),
        "items": findings,
    }
