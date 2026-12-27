# contract-review-mcp

[![CI](https://github.com/tarunag10/contract-review-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/tarunag10/contract-review-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Read-only MCP server patterns and examples for contract review workflows.

A small, dependency-free starter kit in Python 3.10+: plain-text clause
extraction with character offsets, keyword checklist evaluation with citations,
JSON/Markdown reports, and a tiny stdio MCP-style JSON-RPC server with
read-only tools. Runs locally; no network, no LLM, no runtime dependencies.

## What this is

- **Clause segmentation** - `extract_clauses` finds numbered, ALL-CAPS and
  Markdown headings and returns each clause with `start`/`end` character
  offsets in the source text.
- **Checklist review** - evaluates a bundled `general_commercial` checklist
  (governing law, term/renewal, termination, confidentiality, liability, data
  protection, assignment, notices, force majeure, entire agreement) and returns
  `found`/`not_found` per item with citation offsets and excerpts.
- **MCP-style read-only server** - newline-delimited JSON-RPC on stdio:
  `initialize`, `tools/list`, `tools/call`, `ping`; three tools, all with
  `readOnlyHint: true` and `destructiveHint: false`.
- **Custom checklists** - load your own item/keyword checklist from JSON.

## What this is not

- Not a legal review: keyword `found` is not "compliant" and `not_found` is not
  "absent"; a reviewer must read the cited text.
- Not a PDF/DOCX parser (plain UTF-8 text only; undecodable bytes replaced).
- Not a full MCP SDK or server framework; it is a small, readable example of
  the protocol shape, with no third-party dependencies.
- No writes to documents, no network, no model calls.

## Install

Requires Python 3.10 or newer.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

Or with uv:

```bash
uv venv
uv pip install -e ".[dev]"
```

Without installing: `PYTHONPATH=src python3 -m contract_review_mcp --help`.

## Usage

### Extract clauses with offsets

```bash
contract-review-mcp extract --file evals/fixtures/contract.txt
```

```json
{
  "ok": true,
  "read_only": true,
  "document": {"path": "…/contract.txt", "chars": 752, "clause_count": 9, "sha256": "631788ed…"},
  "clause_count": 9,
  "clauses": [
    {"id": "clause-1", "heading": "MASTER SERVICES AGREEMENT", "start": 0, "end": 102, "line": 1, "chars": 102, "text": "MASTER SERVICES AGREEMENT\n\n…"},
    {"id": "clause-6", "heading": "5. Governing Law", "start": 454, "end": 531, "line": 17, "chars": 77, "text": "5. Governing Law\nThis Agreement is governed by the laws of England and Wales."}
  ]
}
```

`text[start:end]` is exactly the clause text, so a reviewer (or a UI) can jump
to the citation.

### Review against the checklist

```bash
contract-review-mcp review --file evals/fixtures/contract.txt
```

```json
{
  "ok": true,
  "read_only": true,
  "document": {"path": "…/contract.txt", "sha256": "631788ed…", "clause_count": 9},
  "checklist": {
    "id": "general_commercial",
    "title": "General commercial contract checklist (starter)",
    "items": [
      {
        "id": "confidentiality",
        "title": "Confidentiality",
        "status": "found",
        "severity": "medium",
        "citation_count": 1,
        "citations": [
          {"clause_id": "clause-3", "heading": "2. Confidentiality", "start": 199, "end": 278, "line": 8, "confidence": "heading", "excerpt": "2. Confidentiality Each party shall keep Confidential Information confidential."}
        ],
        "note": "Keyword match only. Read the cited clause(s) and confirm it is complete and acceptable for this matter."
      }
    ]
  },
  "summary": {"clauses": 9, "items": 10, "found": 8, "not_found": 2},
  "warnings": [],
  "disclaimer": "Checklist output is a starter pattern for contract review, not legal advice or a compliance determination. Keyword matches must be verified by a qualified human reviewer."
}
```

Markdown for a ticket note:

```bash
contract-review-mcp review --file evals/fixtures/contract.txt --format markdown
```

```markdown
# Contract review checklist

- **Clauses:** 9 | **Checklist items:** 10 | **Found:** 8 | **Not found:** 2

## Findings

- [x] **Governing law and jurisdiction** (high, found)
  - Question: Which law governs, and which courts or forum decide disputes?
  - Cite: `clause-6` [454:531] line 17 (5. Governing Law; heading match) - "5. Governing Law This Agreement is governed by the laws of England and Wales."
- [ ] **Force majeure** (low, not_found)
  - No keyword match; verify manually.
```

### Custom checklist

```bash
contract-review-mcp review --file contract.txt --checklist-file my-checklist.json
```

```json
{
  "id": "custom_nda",
  "title": "Custom NDA checklist",
  "items": [
    {"id": "non_solicit", "title": "Non-solicitation", "keywords": ["non-solicitation", "solicit"], "severity": "medium"}
  ]
}
```

`severity` defaults to `medium`; `question` and `guidance` are optional.

### MCP-style stdio server

```bash
contract-review-mcp serve --root ./documents
```

MCP client configuration example (any stdio MCP client; adjust paths):

```json
{
  "mcpServers": {
    "contract-review": {
      "command": "contract-review-mcp",
      "args": ["serve", "--root", "/path/to/documents"]
    }
  }
}
```

Messages are newline-delimited JSON-RPC 2.0. Supported methods: `initialize`,
`notifications/initialized`, `ping`, `tools/list`, `tools/call`. A quick manual
probe:

```bash
printf '%s\n%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  | contract-review-mcp serve --root evals/fixtures
```

```json
{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2024-11-05","capabilities":{"tools":{"listChanged":false}},"serverInfo":{"name":"contract-review-mcp","version":"0.1.0"}}}
```

Tools:

| Tool | Read-only | Purpose |
| ---- | --------- | ------- |
| `contract_extract_clauses` | yes | Return clauses with headings and offsets for a local text file |
| `contract_review_checklist` | yes | Evaluate a checklist and return citations (optional `checklist_id`) |
| `contract_list_checklists` | yes | List bundled checklist ids and titles |

Tool calls return `content` (JSON text), `structuredContent`, and `isError`.
Paths are resolved under `--root`; paths that escape it or do not exist return
`isError: true` with `error.code` (`invalid_path`, `not_found`,
`invalid_arguments`, `unknown_tool`, `unknown_checklist`).

### Library

```python
from contract_review_mcp.review import review_file, extract_file
from contract_review_mcp.segmentation import extract_clauses

clauses = extract_clauses(open("contract.txt", encoding="utf-8").read())
report = review_file("contract.txt")
print(report["summary"])
for item in report["checklist"]["items"]:
    print(item["id"], item["status"], [c["start"] for c in item["citations"]])
```

## How segmentation and citations work

- A clause starts at a heading line: a numbered line (`1.`, `1.2`, `Section 1`,
  `Article 2`), an ALL-CAPS line of up to 60 characters, or a Markdown heading.
- Text before the first heading becomes a `preamble` clause; with no headings
  the whole document is `clause-1`.
- Clause `end` excludes trailing whitespace, and `text[start:end]` equals the
  clause text exactly.
- Checklist matching is case-insensitive whole-word/phrase keyword search per
  item. Citation `confidence` is `heading` if the heading matched, else `body`.
  Up to 5 citations are shown per item; `citation_count` is the total.

## Safety model

Read-only by default: nothing edits source documents, the server only reads
files under `--root`, every tool declares `readOnlyHint: true`, and reports
carry the source SHA-256 and exact citation offsets. Human review is required
before relying on any finding. No network calls. See [SAFETY.md](SAFETY.md).

## Scope and limitations

- Plain text only; headings are heuristics and may mis-split unusual layouts
  (tables, inline numbering, multi-column text).
- Keyword checklist items can miss paraphrases and can cite incidental matches
  (for example "notice" in a renewal clause). `not_found` means "no keyword
  match", not "no clause".
- Clause `text` is included by `extract` and omitted from `review` clause
  metadata (citations carry excerpts).
- The stdio server is single-threaded, supports the listed methods only, and
  has no auth (local process). Protocol version is echoed from the client.
- Files over 10,000,000 bytes are rejected; documents over 2,000,000 characters
  are rejected. Non-UTF-8 bytes are replaced.
- Example contract in `evals/fixtures/` is illustrative, not legal content.

## Not legal advice

Outputs are workflow examples, not legal advice or a compliance determination.
A qualified human reviewer must check the cited text and the full contract.

## Development

```bash
ruff check .
pytest
python evals/run_evals.py
```

CI runs the same on Python 3.10-3.13. See [CONTRIBUTING.md](CONTRIBUTING.md),
[ROADMAP.md](ROADMAP.md), [CHANGELOG.md](CHANGELOG.md), [AGENTS.md](AGENTS.md).

## License

MIT - see [LICENSE](LICENSE).
