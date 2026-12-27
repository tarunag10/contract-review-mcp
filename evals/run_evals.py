"""Deterministic evals for contract-review-mcp (no network, no LLM)."""

from __future__ import annotations

import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contract_review_mcp.cli import main  # noqa: E402
from contract_review_mcp.mcp_server import ContractReviewServer, ToolError  # noqa: E402
from contract_review_mcp.review import ReviewError, review_text  # noqa: E402
from contract_review_mcp.segmentation import extract_clauses  # noqa: E402

MISSING = object()


def matches(actual: Any, expected: Any) -> bool:
    if isinstance(expected, dict):
        if set(expected) == {"$contains"}:
            needle = expected["$contains"]
            if isinstance(actual, str):
                return isinstance(needle, str) and needle in actual
            if isinstance(actual, list):
                if isinstance(needle, str):
                    return any(isinstance(item, str) and needle in item for item in actual)
                return any(matches(item, needle) for item in actual)
            return False
        if set(expected) == {"$len"}:
            try:
                return len(actual) == expected["$len"]
            except TypeError:
                return False
        if set(expected) == {"$gte"}:
            return isinstance(actual, (int, float)) and actual >= expected["$gte"]
        if not isinstance(actual, dict):
            return False
        return all(matches(actual.get(key, MISSING), value) for key, value in expected.items())
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(matches(a, e) for a, e in zip(actual, expected, strict=True))
        )
    return actual == expected


def _fixture(name: str) -> str:
    return (ROOT / "evals" / "fixtures" / name).read_text(encoding="utf-8")


def review_result(case: dict[str, Any]) -> dict[str, Any]:
    text = case.get("text") if "text" in case else _fixture(case.get("fixture", "contract.txt"))
    try:
        report = review_text(
            text,
            source_name=case.get("fixture", "inline.txt"),
            checklist_id=case.get("checklist_id", "general_commercial"),
            checklist=case.get("custom_checklist"),
        )
    except ReviewError as exc:
        return {"ok": False, "error": exc.to_dict()}
    citations_ok = True
    clause_bounds = {(clause["id"], clause["start"], clause["end"]) for clause in report["clauses"]}
    for item in report["checklist"]["items"]:
        for citation in item["citations"]:
            key = (citation["clause_id"], citation["start"], citation["end"])
            if key not in clause_bounds:
                citations_ok = False
            snippet = text[citation["start"] : citation["end"]]
            if not snippet.strip():
                citations_ok = False
    report["invariants"] = {"citations_in_range": citations_ok}
    return report


def run_case(case: dict[str, Any], tmp: Path) -> tuple[bool, str]:
    kind = case["kind"]
    if kind == "review":
        result = review_result(case)
        return matches(result, case["expect"]), json.dumps(result, sort_keys=True)[:600]

    if kind == "extract":
        text = _fixture(case.get("fixture", "contract.txt"))
        if case.get("check_offsets"):
            clauses = extract_clauses(text)
            slices_ok = all(text[c["start"] : c["end"]] == c["text"] for c in clauses)
            ordered = all(a["end"] <= b["start"] for a, b in zip(clauses, clauses[1:], strict=False))
            result = {"ok": True, "count": len(clauses), "slices_match": slices_ok, "ordered": ordered}
        else:
            clauses = extract_clauses(text)
            result = {
                "ok": True,
                "count": len(clauses),
                "headings": [clause["heading"] for clause in clauses],
            }
        return matches(result, case["expect"]), json.dumps(result, sort_keys=True)[:500]

    if kind == "mcp_call":
        fixture = case.get("fixture", "contract.txt")
        (tmp / fixture).write_text(_fixture(fixture), encoding="utf-8")
        server = ContractReviewServer(root=tmp)
        arguments = dict(case.get("arguments", {}))
        for key, value in list(arguments.items()):
            if isinstance(value, str):
                arguments[key] = value.replace("{tmp}", str(tmp))
        try:
            structured = server.call_tool(case["tool"], arguments)
        except ToolError as exc:
            structured = {"ok": False, "error": exc.to_dict()}
        return matches(structured, case["expect"]), json.dumps(structured, sort_keys=True)[:500]

    if kind == "cli":
        args = [
            arg.replace("{tmp}", str(tmp)).replace(
                "{fixture}", str(tmp / Path(case.get("fixture", "contract.txt")).name)
            )
            for arg in case["args"]
        ]
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            exit_code = main(args)
        output = buffer.getvalue()
        ok = exit_code == case["expect_exit"]
        if ok and case.get("expect_json") is not None:
            ok = matches(json.loads(output), case["expect_json"])
        if ok and case.get("expect_text_contains") is not None:
            ok = all(needle in output for needle in case["expect_text_contains"])
        return ok, output.strip()[:500]

    raise ValueError(f"unknown eval kind {kind!r}")


def main_evals() -> int:
    cases = sorted((ROOT / "evals" / "cases").glob("*.json"))
    failures = 0
    for case_file in cases:
        case = json.loads(case_file.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            fixture = case.get("fixture")
            if fixture and case["kind"] == "cli":
                (tmp / fixture).write_text(_fixture(fixture), encoding="utf-8")
            try:
                ok, detail = run_case(case, tmp)
            except Exception as exc:  # noqa: BLE001
                ok, detail = False, f"{type(exc).__name__}: {exc}"
        print(f"{'PASS' if ok else 'FAIL'} {case['name']}" + ("" if ok else f" :: {detail}"))
        if not ok:
            failures += 1
    print(f"\n{len(cases) - failures}/{len(cases)} eval cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main_evals())
