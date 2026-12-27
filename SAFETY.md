# Safety Model

`contract-review-mcp` reads contracts that may be privileged or confidential and
returns review patterns. The default posture is read-only: nothing edits the
source, the MCP tools only read local files under an allowed root, and every
finding cites exact character offsets for a human to check.

This file is written for both users and maintainers. It resolves the project's
safety documentation issue (#3).

## Read-only defaults

- `extract_clauses`, `extract_text`, `extract_file`, `review_text`,
  `review_file` and `evaluate_checklist` are pure over their inputs; the source
  file/text is never modified.
- The CLI writes only when `--out` is passed; otherwise it prints JSON or
  Markdown to stdout.
- All three MCP tools declare `readOnlyHint: true`, `destructiveHint: false`,
  `idempotentHint: true`, `openWorldHint: false`.
- The stdio server supports only read methods (`initialize`, `ping`,
  `tools/list`, `tools/call`); there are no write tools.
- No hidden outbound network calls, no LLM calls, no telemetry. Stdlib only.

## Human review requirements

Require a human reviewer before:

- relying on a `found` item as complete or acceptable (it is a keyword match);
- treating `not_found` as absence of a clause (wording may differ);
- using the checklist for a playbook decision, risk sign-off, or advice;
- editing the contract, sending comments, or approving a redline.

Findings include `question`, `guidance`, citation offsets, line numbers and
excerpts so a reviewer can check the cited text. Approvals are per output:
reports include the source SHA-256 (for files), clause offsets and checklist id,
so a review decision can be tied to exact bytes.

## Explainability and auditability

- Every clause has `id`, `heading`, `start`, `end`, `line`, `chars`, and (for
  extract) `text`; `text[start:end]` is the exact source slice.
- Citations carry `clause_id`, `start`, `end`, `line`, `confidence`
  (`heading` or `body`) and a bounded excerpt.
- Reports include the checklist id/title, counts (`found`, `not_found`), any
  warnings (empty document, no headings) and the disclaimer.
- `extract` and `review` compute SHA-256 and byte size for files.
- The server returns `structuredContent` plus JSON text content, and sets
  `isError` for tool errors with a stable `error.code`.
- There is no built-in audit log: persist the JSON or Markdown report with the
  matter record; do not log full contract text unless needed.

## Sensitive data boundaries

Treat as sensitive unless a local policy says otherwise: privileged or
confidential legal material; personal, financial, employment, and
government-identifier data; credentials; investigations and audit evidence.

The toolkit minimises exposure:

- local files only; the server reads only under `--root` (default: its working
  directory) and rejects escaping paths;
- bounded files (10,000,000 bytes) and documents (2,000,000 characters);
- reports use excerpts (240 chars) rather than full clause text, except
  `extract` which returns clause text by design;
- no network, no external storage, no hidden copies.

## Failure behaviour

- Missing file or permission error: `read_error`; oversized file:
  `file_too_large`; oversized document: `document_too_long`; non-string:
  `invalid_input`.
- Unknown checklist: `unknown_checklist`; bad custom checklist:
  `invalid_checklist` with per-field details, or `read_error`.
- CLI errors are `{ok: false, error: {code, message, details}}` with exit 2; no
  partial report is produced.
- Server errors inside `tools/call` return `isError: true` with
  `structuredContent.error`; unknown methods return JSON-RPC error `-32601`,
  invalid params `-32602`, malformed JSON `-32700`.
- An empty document returns a valid report with a warning and all items
  `not_found` rather than guessing.

## How this repository implements the safety issue

| Requirement | Implementation |
| ----------- | -------------- |
| Read-only defaults for documents | Pure functions; CLI writes only with `--out`; MCP tools annotated read-only; no write tools |
| Explicit approval before edits, uploads, comments, PRs | Reports carry SHA-256, clause offsets, checklist id; reviewer checks each citation; nothing is sent automatically |
| Audit logs for tool calls and generated outputs | Deterministic reports with citations and hashes; server tool calls return structured content; persist output for the matter (no built-in log) |
| Clear boundaries for privileged/confidential/personal data | Local-only reads, `--root` sandbox, size bounds, excerpts, no network, no hidden copies |

## Maintainer expectations

- New tools must be read-only or clearly annotated; server-only methods stay
  read-only.
- New checklist items need tests for `found`/`not_found`, citation offsets and
  invalid input.
- Never change offsets or citation fields without tests that slice the source.
- Keep the disclaimer and "human review" wording in outputs.
- Do not add network calls, LLM calls, or runtime dependencies.
