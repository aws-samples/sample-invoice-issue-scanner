<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Agent Tool Itinerary

Canonical registry of all tools available to the Invoice Review Agent.

## Tool Registry

| Tool | Module | Input | Output | When to Call |
|------|--------|-------|--------|--------------|
| `get_daily_error_report` | `invoice_analysis` | (none) | Flagged invoices + summary | User asks about today's flags or error report |
| `get_invoice_detail` | `invoice_analysis` | `invoice_id: str` | Full enriched invoice record | User asks about a specific invoice |
| `compare_invoice_pair` | `invoice_analysis` | `invoice_id_1: str, invoice_id_2: str` | Side-by-side comparison data | User asks to compare two invoices (Rules 2, 4) |
| `get_ai_similarity_analysis` | `invoice_analysis` | `invoice_id_1: str, invoice_id_2: str` | AI analysis with score + explanation | User asks about AI similarity (Rule 5) |
| `search_historical_invoices` | `invoice_analysis` | `vendor?, site?, invoice_num?, work_order?` | Matching historical invoices | User searches for invoices or original of revised |

## Tool Dependency Order

```
get_daily_error_report
├── get_invoice_detail (for keyword rules 1, 3)
├── compare_invoice_pair (for duplicate rules 2, 4)
│   └── (may lead to) search_historical_invoices
└── get_ai_similarity_analysis (for rule 5)
    └── compare_invoice_pair (for context)
```
