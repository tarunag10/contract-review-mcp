# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-27

### Added

- Plain-text clause extraction with numbered/ALL-CAPS/Markdown headings and exact character offsets.
- Keyword checklist evaluation (`general_commercial`) returning found/not_found with citations, line numbers and excerpts.
- Custom checklist JSON loader with validation.
- JSON and Markdown reports with SHA-256, warnings and not-legal-advice disclaimer.
- Stdio MCP-style JSON-RPC server (initialize, ping, tools/list, tools/call) with three read-only tools and `--root` path sandbox.
- CLI: `extract`, `review`, `checklists`, `serve`.

### Documentation

- Rewrote README with overview, install, usage, safety model, scope, and
  "not legal advice" notice.
- Added SAFETY.md, ROADMAP.md, CONTRIBUTING.md, SECURITY.md,
  CODE_OF_CONDUCT.md, AGENTS.md.
- Added issue templates, PR template, Dependabot config, and CI
  (Python 3.10-3.13 with ruff, pytest, and evals).

### Tests

- `pytest` suite covering happy paths, invalid input, and safety behaviour.
- Deterministic eval cases under `evals/` with a runner (no network, no LLM).
