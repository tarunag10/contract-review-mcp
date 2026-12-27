"""Tests for the CLI."""

from __future__ import annotations

import json
import sys

from conftest import CONTRACT

from contract_review_mcp.cli import main


def write_contract(tmp_path):
    path = tmp_path / "contract.txt"
    path.write_text(CONTRACT, encoding="utf-8")
    return path


def test_cli_extract(capsys, tmp_path):
    path = write_contract(tmp_path)
    assert main(["extract", "--file", str(path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["clause_count"] == 9
    assert report["clauses"][0]["heading"] == "MASTER SERVICES AGREEMENT"


def test_cli_extract_out_file(capsys, tmp_path):
    path = write_contract(tmp_path)
    out = tmp_path / "clauses.json"
    assert main(["extract", "--file", str(path), "--out", str(out)]) == 0
    assert capsys.readouterr().out == ""
    assert json.loads(out.read_text(encoding="utf-8"))["clause_count"] == 9


def test_cli_review_json(capsys, tmp_path):
    path = write_contract(tmp_path)
    assert main(["review", "--file", str(path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["summary"] == {"clauses": 9, "items": 10, "found": 8, "not_found": 2}
    assert report["checklist"]["id"] == "general_commercial"


def test_cli_review_markdown(capsys, tmp_path):
    path = write_contract(tmp_path)
    assert main(["review", "--file", str(path), "--format", "markdown"]) == 0
    output = capsys.readouterr().out
    assert output.startswith("# Contract review checklist")
    assert "- [x] **Confidentiality**" in output
    assert "not legal advice" in output


def test_cli_review_custom_checklist(capsys, tmp_path):
    path = write_contract(tmp_path)
    checklist = tmp_path / "checklist.json"
    checklist.write_text(
        json.dumps(
            {
                "id": "custom",
                "title": "Custom",
                "items": [
                    {"id": "x", "title": "Force majeure", "keywords": ["force majeure"]}
                ],
            }
        ),
        encoding="utf-8",
    )
    assert main(["review", "--file", str(path), "--checklist-file", str(checklist)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["checklist"]["id"] == "custom"
    assert report["checklist"]["items"][0]["status"] == "not_found"


def test_cli_errors(capsys, tmp_path):
    assert main(["extract", "--file", str(tmp_path / "missing.txt")]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "read_error"

    path = write_contract(tmp_path)
    assert main(["review", "--file", str(path), "--checklist-id", "nope"]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "unknown_checklist"

    bad = tmp_path / "bad.json"
    bad.write_text("nope", encoding="utf-8")
    assert main(["review", "--file", str(path), "--checklist-file", str(bad)]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid_checklist"


def test_cli_checklists(capsys):
    assert main(["checklists"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["checklists"] == [
        {"id": "general_commercial", "title": "General commercial contract checklist (starter)"}
    ]


def test_cli_serve(capsys, tmp_path, monkeypatch):
    write_contract(tmp_path)
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "contract_extract_clauses", "arguments": {"path": "contract.txt"}},
        },
    ]
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO("".join(json.dumps(m) + "\n" for m in messages)))
    assert main(["serve", "--root", str(tmp_path)]) == 0
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert lines[0]["result"]["serverInfo"]["name"] == "contract-review-mcp"
    assert lines[1]["result"]["structuredContent"]["clause_count"] == 9


def test_cli_version(capsys):
    try:
        main(["--version"])
    except SystemExit as exc:
        assert exc.code == 0
    else:
        raise AssertionError("--version should exit")
    assert "contract-review-mcp 0.1.0" in capsys.readouterr().out
