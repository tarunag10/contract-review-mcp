"""Read-only clause extraction and checklist review over plain-text contracts.

Standard library only. Everything is deterministic and local: no network calls,
no LLM calls, no writes to source documents.

- :func:`extract_clauses` segments text into clauses with character offsets.
- :func:`review_text` / :func:`review_file` evaluate a checklist and return a
  JSON report with citations.
- :mod:`contract_review_mcp.mcp_server` provides MCP-style read-only tool specs
  and a tiny stdio server example.
"""

__version__ = "0.1.0"

DISCLAIMER = (
    "Checklist output is a starter pattern for contract review, not legal advice "
    "or a compliance determination. Keyword matches must be verified by a "
    "qualified human reviewer."
)

__all__ = ["DISCLAIMER", "__version__"]
