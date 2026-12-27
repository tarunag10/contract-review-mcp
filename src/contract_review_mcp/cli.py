"""Command-line interface: ``python -m contract_review_mcp``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .checklist import list_checklists, load_checklist
from .mcp_server import ContractReviewServer
from .review import (
    ChecklistError,
    ReviewError,
    extract_file,
    render_markdown,
    review_file,
)


def _emit_json(payload: Any) -> None:
    json.dump(payload, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")


def _failure(code: str, message: str, details: list[str] | None = None) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message, "details": details or []}}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="contract-review-mcp",
        description="Read-only clause extraction and checklist review for plain-text contracts.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    extract = sub.add_parser("extract", help="split a contract into clauses with offsets")
    extract.add_argument("--file", required=True, help="plain-text contract")
    extract.add_argument("--out", help="write JSON to this file instead of stdout")

    review = sub.add_parser("review", help="evaluate a checklist with citations")
    review.add_argument("--file", required=True, help="plain-text contract")
    review.add_argument("--checklist-id", default="general_commercial", help="bundled checklist id")
    review.add_argument("--checklist-file", help="custom checklist JSON file")
    review.add_argument("--format", choices=["json", "markdown"], default="json")
    review.add_argument("--out", help="write output to this file instead of stdout")

    sub.add_parser("checklists", help="list bundled checklist definitions")

    serve = sub.add_parser("serve", help="run the stdio MCP-style JSON-RPC server")
    serve.add_argument("--root", default=".", help="restrict file reads to this directory")

    return parser


def _run_review(args: argparse.Namespace) -> int:
    try:
        custom = load_checklist(args.checklist_file) if args.checklist_file else None
        report = review_file(args.file, checklist_id=args.checklist_id, checklist=custom)
    except (ReviewError, ChecklistError) as exc:
        _emit_json({"ok": False, "error": exc.to_dict()})
        return 2
    if args.format == "markdown":
        output = render_markdown(report)
        if args.out:
            Path(args.out).write_text(output, encoding="utf-8")
        else:
            sys.stdout.write(output)
        return 0
    if args.out:
        Path(args.out).write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    else:
        _emit_json(report)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "extract":
        try:
            report = extract_file(args.file)
        except ReviewError as exc:
            _emit_json({"ok": False, "error": exc.to_dict()})
            return 2
        if args.out:
            Path(args.out).write_text(
                json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        else:
            _emit_json(report)
        return 0

    if args.command == "review":
        return _run_review(args)

    if args.command == "checklists":
        _emit_json({"ok": True, "checklists": list_checklists()})
        return 0

    if args.command == "serve":
        return ContractReviewServer(root=args.root).serve()

    parser.error(f"unknown command {args.command!r}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
