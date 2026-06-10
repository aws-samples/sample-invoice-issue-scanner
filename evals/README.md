<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Evaluation Framework (Work in Progress)

> This module is planned but not yet implemented. The structure below outlines the intended evaluation approach.

## Evaluation Layers

| Layer | What It Measures | Method |
|-------|-----------------|--------|
| Tool Selection | Does the agent call the right tools for a given query? | Send test prompts, check tool invocation logs |
| Response Quality | Are answers accurate, concise, and well-structured? | Human review + automated length/keyword checks |
| End-to-End | Does the full flow (query → tool → response) produce correct results? | Scenario-based test suite with expected outcomes |

## Key Scenarios

1. "Show me today's flagged invoices" → should call `get_daily_error_report`
2. "Compare INV-002 and INV-003" → should call `compare_invoice_pair`
3. "Why were invoices 7697 and 7698 flagged?" → should call `get_ai_similarity_analysis`
4. "Find the original version of revised invoice 7454" → should call `search_historical_invoices`
