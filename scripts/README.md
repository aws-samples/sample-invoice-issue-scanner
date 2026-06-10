<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Scripts

Utility scripts for document conversion and monitoring.

## Utilities

| Script | Description |
|--------|-------------|
| `generate_synthetic_pdfs.py` | Generate synthetic PDF invoices for exception detail views |
| `watch_inbox.py` | Monitor S3 inbox bucket for new uploads (dev/debug) |

## Document Conversion (Pandoc)

| Script | Description |
|--------|-------------|
| `md-to-word.bat` | Convert Markdown to Word (.docx) |
| `md-to-pdf.bat` | Convert Markdown to PDF |
| `word-to-md.bat` | Convert Word to Markdown |
| `convert-all-md.bat` | Batch convert all .md files to .docx |

## Data Generation

Invoice generation and seeding scripts live in [`db/seed/`](../db/README.md) — not in this folder.
