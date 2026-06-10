<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Invoice Review Agent

Strands-based AI agent for analyzing vendor invoices and detecting duplicate billing, cost responsibility issues, and semantic similarity.

## Architecture

The agent uses three detection engines:

- **Engine A — Keyword Scanner** (Rules 1 & 3): Detects "Issue" and "Revised" keywords
- **Engine B — Structured Data Matcher** (Rules 2 & 4): Detects duplicate Work Order # and Date+Amount pairs
- **Engine C — AI Semantic Analyzer** (Rule 5): Two-pass semantic similarity using embeddings + Claude

## Files

| File | Purpose |
|------|---------|
| `main.py` | CLI entry point — interactive and single-query modes |
| `runtime.py` | AgentCore HTTP entrypoint (stub) |
| `system_prompt.py` | Agent system prompt |
| `data_loader.py` | Shared data access layer for JSON invoice data |
| `tools/invoice_analysis.py` | Invoice retrieval, comparison, and search tools |

## Usage

```bash
# Interactive mode
uv run python -m agent.main

# Single query
uv run python -m agent.main --query "Show me today's flagged invoices"
```

## Tools

| Tool | Description |
|------|-------------|
| `get_daily_error_report` | Retrieve all flagged invoices with summary counts |
| `get_invoice_detail` | Get full details for a single invoice |
| `compare_invoice_pair` | Side-by-side comparison of a duplicate pair |
| `get_ai_similarity_analysis` | AI semantic similarity analysis for Rule 5 pairs |
| `search_historical_invoices` | Search the 90-day historical invoice store |
