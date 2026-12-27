"""MCP-style read-only tool specs and a tiny stdio JSON-RPC server example.

Message framing follows MCP stdio: one JSON-RPC message per line, no embedded
newlines. Supported methods: ``initialize``, ``notifications/initialized``,
``ping``, ``tools/list``, ``tools/call``. No third-party dependencies.

Start it with::

    contract-review-mcp serve --root ./documents
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TextIO

from . import __version__
from .checklist import list_checklists
from .review import ReviewError, extract_file, review_file

TOOLS: list[dict[str, Any]] = [
    {
        "name": "contract_extract_clauses",
        "description": (
            "Read a local plain-text contract and return clauses with headings and "
            "character offsets. Read-only; no network."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "minLength": 1, "maxLength": 4096},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "contract_review_checklist",
        "description": (
            "Read a local plain-text contract and evaluate a checklist, returning "
            "keyword findings with citation offsets. Read-only; not legal advice."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "minLength": 1, "maxLength": 4096},
                "checklist_id": {"type": "string", "minLength": 1, "maxLength": 64},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
    {
        "name": "contract_list_checklists",
        "description": "List bundled read-only checklist definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    },
]

_SPEC_BY_NAME = {spec["name"]: spec for spec in TOOLS}
_PROTOCOL_VERSION = "2024-11-05"


class ToolError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message}


def _validate_arguments(name: str, arguments: Any) -> dict[str, Any]:
    spec = _SPEC_BY_NAME[name]
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ToolError("invalid_arguments", "arguments must be a JSON object")
    schema = spec["inputSchema"]
    properties = schema.get("properties", {})
    for required in schema.get("required", []):
        if required not in arguments:
            raise ToolError("invalid_arguments", f"missing required argument {required!r}")
    if schema.get("additionalProperties") is False:
        for key in arguments:
            if key not in properties:
                raise ToolError("invalid_arguments", f"unexpected argument {key!r}")
    for key, value in arguments.items():
        prop = properties.get(key, {})
        if prop.get("type") == "string":
            if not isinstance(value, str) or not value:
                raise ToolError("invalid_arguments", f"{key!r} must be a non-empty string")
            if "maxLength" in prop and len(value) > prop["maxLength"]:
                raise ToolError("invalid_arguments", f"{key!r} is too long")
    return arguments


class ContractReviewServer:
    """Handle MCP JSON-RPC messages against local files under ``root``."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root).resolve() if root is not None else Path.cwd()
        self.server_info = {"name": "contract-review-mcp", "version": __version__}

    def _resolve(self, raw_path: str) -> Path:
        candidate = Path(raw_path).expanduser()
        resolved = (candidate if candidate.is_absolute() else self.root / candidate).resolve()
        if resolved != self.root and self.root not in resolved.parents:
            raise ToolError("invalid_path", f"path {raw_path!r} escapes allowed root {self.root}")
        if not resolved.is_file():
            raise ToolError("not_found", f"file not found: {raw_path}")
        return resolved

    def call_tool(self, name: str, arguments: Any = None) -> dict[str, Any]:
        if name not in _SPEC_BY_NAME:
            raise ToolError(
                "unknown_tool",
                f"unknown tool {name!r}; available: {', '.join(sorted(_SPEC_BY_NAME))}",
            )
        args = _validate_arguments(name, arguments)
        try:
            if name == "contract_extract_clauses":
                report = extract_file(self._resolve(args["path"]))
                report["document"]["path"] = args["path"]
                return report
            if name == "contract_review_checklist":
                checklist_id = args.get("checklist_id", "general_commercial")
                report = review_file(self._resolve(args["path"]), checklist_id=checklist_id)
                report["document"]["path"] = args["path"]
                return report
            return {"ok": True, "checklists": list_checklists()}
        except ReviewError as exc:
            raise ToolError(exc.code, exc.message) from exc

    def _tool_result(self, structured: dict[str, Any]) -> dict[str, Any]:
        return {
            "content": [{"type": "text", "text": json.dumps(structured, ensure_ascii=False)}],
            "structuredContent": structured,
            "isError": structured.get("ok") is False,
        }

    def _error(self, message_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": message}}

    def handle(self, message: Any) -> dict[str, Any] | None:
        """Handle one decoded JSON-RPC message. Returns None for notifications."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return self._error(message.get("id") if isinstance(message, dict) else None, -32600, "Invalid Request")
        method = message.get("method")
        message_id = message.get("id")
        is_notification = "id" not in message or (
            message_id is None and isinstance(method, str) and method.startswith("notifications/")
        )
        params = message.get("params") or {}

        if method == "initialize":
            result = {
                "protocolVersion": params.get("protocolVersion", _PROTOCOL_VERSION),
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": self.server_info,
            }
            return None if is_notification else {"jsonrpc": "2.0", "id": message_id, "result": result}
        if method == "ping":
            return None if is_notification else {"jsonrpc": "2.0", "id": message_id, "result": {}}
        if method == "tools/list":
            return (
                None
                if is_notification
                else {"jsonrpc": "2.0", "id": message_id, "result": {"tools": TOOLS}}
            )
        if method == "tools/call":
            if not isinstance(params, dict) or not isinstance(params.get("name"), str):
                return self._error(message_id, -32602, "Invalid params: tools/call needs a tool name")
            try:
                structured = self.call_tool(params["name"], params.get("arguments"))
            except ToolError as exc:
                structured = {"ok": False, "error": exc.to_dict()}
            return (
                None
                if is_notification
                else {"jsonrpc": "2.0", "id": message_id, "result": self._tool_result(structured)}
            )
        if method in ("notifications/initialized", "notifications/cancelled"):
            return None
        if method and method.startswith("notifications/"):
            return None
        return self._error(message_id, -32601, f"Method not found: {method}")

    def serve(self, stream_in: TextIO | None = None, stream_out: TextIO | None = None) -> int:
        """Read newline-delimited JSON-RPC messages until EOF; write responses."""
        source = stream_in or sys.stdin
        sink = stream_out or sys.stdout
        for line in source:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError as exc:
                response: dict[str, Any] | None = self._error(None, -32700, f"Parse error: {exc}")
            else:
                response = self.handle(message)
            if response is not None:
                sink.write(json.dumps(response, ensure_ascii=False, separators=(",", ":")) + "\n")
                sink.flush()
        return 0


__all__ = ["TOOLS", "ContractReviewServer", "ToolError", "serve"]


def serve(root: str | Path | None = None) -> int:
    return ContractReviewServer(root=root).serve()
