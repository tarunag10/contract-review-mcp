"""Tests for MCP-style tool specs and the stdio JSON-RPC server."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

from conftest import CONTRACT

from contract_review_mcp.mcp_server import TOOLS, ContractReviewServer
from contract_review_mcp.review import ReviewError


def make_server(tmp_path: Path) -> ContractReviewServer:
    (tmp_path / "contract.txt").write_text(CONTRACT, encoding="utf-8")
    return ContractReviewServer(root=tmp_path)


def test_tools_are_read_only_annotated():
    assert [tool["name"] for tool in TOOLS] == [
        "contract_extract_clauses",
        "contract_review_checklist",
        "contract_list_checklists",
    ]
    for tool in TOOLS:
        assert tool["annotations"] == {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        }
        assert tool["description"]
        assert tool["inputSchema"]["type"] == "object"


def test_initialize_reports_server_info(tmp_path):
    server = make_server(tmp_path)
    response = server.handle(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}
    )
    assert response["result"]["protocolVersion"] == "2025-03-26"
    assert response["result"]["serverInfo"]["name"] == "contract-review-mcp"
    assert "tools" in response["result"]["capabilities"]


def test_notifications_have_no_response(tmp_path):
    server = make_server(tmp_path)
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/other"}) is None
    assert server.handle({"jsonrpc": "2.0", "method": "ping"}) is None


def test_ping_and_tools_list(tmp_path):
    server = make_server(tmp_path)
    assert server.handle({"jsonrpc": "2.0", "id": 2, "method": "ping"}) == {
        "jsonrpc": "2.0",
        "id": 2,
        "result": {},
    }
    listed = server.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    assert listed["result"]["tools"] == TOOLS


def test_tool_call_extract(tmp_path):
    server = make_server(tmp_path)
    response = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "contract_extract_clauses", "arguments": {"path": "contract.txt"}},
        }
    )
    result = response["result"]
    assert result["isError"] is False
    structured = result["structuredContent"]
    assert structured["ok"] is True
    assert structured["clause_count"] == 9
    assert structured["document"]["path"] == "contract.txt"
    assert json.loads(result["content"][0]["text"]) == structured


def test_tool_call_review(tmp_path):
    server = make_server(tmp_path)
    response = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "contract_review_checklist",
                "arguments": {"path": "contract.txt", "checklist_id": "general_commercial"},
            },
        }
    )
    structured = response["result"]["structuredContent"]
    assert structured["summary"] == {"clauses": 9, "items": 10, "found": 8, "not_found": 2}
    assert structured["read_only"] is True


def test_tool_call_list_checklists(tmp_path):
    server = make_server(tmp_path)
    response = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {"name": "contract_list_checklists", "arguments": {}},
        }
    )
    structured = response["result"]["structuredContent"]
    assert structured["checklists"][0]["id"] == "general_commercial"


def test_tool_errors_are_is_error(tmp_path):
    server = make_server(tmp_path)
    unknown = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {"name": "nope", "arguments": {}},
        }
    )
    assert unknown["result"]["isError"] is True
    assert unknown["result"]["structuredContent"]["error"]["code"] == "unknown_tool"

    missing = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 8,
            "method": "tools/call",
            "params": {"name": "contract_extract_clauses", "arguments": {}},
        }
    )
    assert missing["result"]["isError"] is True
    assert missing["result"]["structuredContent"]["error"]["code"] == "invalid_arguments"

    extra = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 9,
            "method": "tools/call",
            "params": {
                "name": "contract_extract_clauses",
                "arguments": {"path": "contract.txt", "extra": 1},
            },
        }
    )
    assert extra["result"]["structuredContent"]["error"]["code"] == "invalid_arguments"

    not_found = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "contract_extract_clauses", "arguments": {"path": "missing.txt"}},
        }
    )
    assert not_found["result"]["structuredContent"]["error"]["code"] == "not_found"


def test_path_sandbox(tmp_path):
    server = make_server(tmp_path)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "inner.txt").write_text("1. A\nBody.\n", encoding="utf-8")
    outside = tmp_path.parent / f"{tmp_path.name}-outside.txt"
    outside.write_text("1. A\nBody.\n", encoding="utf-8")
    try:
        inside = server.call_tool("contract_extract_clauses", {"path": "sub/inner.txt"})
        assert inside["clause_count"] == 1
        absolute = server.call_tool("contract_extract_clauses", {"path": str(tmp_path / "sub" / "inner.txt")})
        assert absolute["ok"] is True
        try:
            server.call_tool("contract_extract_clauses", {"path": str(outside)})
        except Exception as exc:  # ToolError
            assert "escapes allowed root" in str(exc)
        else:
            raise AssertionError("outside absolute path should fail")
        try:
            server.call_tool("contract_extract_clauses", {"path": "../nope.txt"})
        except Exception as exc:
            assert "escapes allowed root" in str(exc)
        else:
            raise AssertionError("traversal should fail")
    finally:
        outside.unlink(missing_ok=True)


def test_bad_checklist_id_becomes_tool_error(tmp_path):
    server = make_server(tmp_path)
    try:
        server.call_tool("contract_review_checklist", {"path": "contract.txt", "checklist_id": "nope"})
    except Exception as exc:
        assert exc.code == "unknown_checklist"  # type: ignore[attr-defined]
    else:
        raise AssertionError("unknown checklist should raise")


def test_unknown_method_and_invalid_request(tmp_path):
    server = make_server(tmp_path)
    unknown = server.handle({"jsonrpc": "2.0", "id": 11, "method": "resources/list"})
    assert unknown["error"]["code"] == -32601
    invalid = server.handle({"id": 12, "method": "ping"})
    assert invalid["error"]["code"] == -32600
    bad_params = server.handle({"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {}})
    assert bad_params["error"]["code"] == -32602


def test_serve_newline_delimited_roundtrip(tmp_path):
    server = make_server(tmp_path)
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "contract_list_checklists", "arguments": {}},
        },
    ]
    stream = "".join(json.dumps(message) + "\n" for message in messages) + "not-json\n"
    out = StringIO()
    assert server.serve(StringIO(stream), out) == 0
    responses = [json.loads(line) for line in out.getvalue().splitlines()]
    assert len(responses) == 3
    assert responses[0]["id"] == 1
    assert responses[1]["result"]["structuredContent"]["ok"] is True
    assert responses[2]["error"]["code"] == -32700


def test_review_error_is_wrapped():
    assert issubclass(ReviewError, ValueError)
