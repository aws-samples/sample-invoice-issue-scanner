<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Database — Schema and Seed Scripts

Aurora Serverless v2 (managed PostgreSQL 16) with pgvector extension for embedding storage and similarity search.

## Structure

```
db/
├── schema.sql                       # DDL: tables, indexes, extensions
├── migrations/
│   └── 003_ingest_batches.sql       # Batch tracking + ingest_log tables
└── seed/
    ├── generate_invoices.py         # Generates ~60 synthetic HVAC invoices
    ├── embed_and_seed.py            # Embeds descriptions (Amazon Titan v2) and inserts into Amazon Aurora
    ├── load_custom_invoices.py      # Load ad-hoc test invoices from JSON
    ├── reset_custom_invoices.py     # Remove CUSTOM-* invoices (demo cleanup)
    ├── reset_test_invoices.py       # Remove TEST-* invoices (upload testing cleanup)
    ├── sample_custom_invoices.json  # Example custom invoice file
    ├── test_upload_invoices.json    # 30 synthetic invoices for upload testing
    ├── test_batches/                # Same 30 invoices split into domain batches:
    │   ├── batch_refrigeration.json     # 6 invoices (TEST-001 to 006)
    │   ├── batch_plumbing_hvac.json     # 6 invoices (TEST-007 to 012)
    │   ├── batch_building_services.json # 6 invoices (TEST-013 to 018)
    │   ├── batch_electrical_fire.json   # 4 invoices (TEST-019 to 022)
    │   └── batch_painting_grounds.json  # 8 invoices (TEST-023 to 030)
    └── invoices_generated.json      # Output of generate_invoices.py (gitignored)
```

## First-time setup

```bash
# 1. Deploy Aurora (creates cluster + secret)
uv run python deploy/deploy_aurora.py

# 2. Generate synthetic invoices
uv run python db/seed/generate_invoices.py

# 3. Embed and seed (calls Amazon Bedrock Titan, inserts into Amazon Aurora)
uv run python db/seed/embed_and_seed.py
```

## Schema overview

Two tables:

| Table | Purpose |
|---|---|
| `invoices` | Invoice records with embeddings (`vector(1024)` column) |
| `similarity_results` | Cached Pass 2 analysis output (scores, explanation, recommendation) |

Key indexes:
- HNSW index on `invoices.embedding` for fast nearest-neighbor search
- B-tree on `(vendor_normalized, site_id)` for pre-filtering
- Unique index on `(invoice_id_1, invoice_id_2)` for result deduplication

See [ARCHITECTURE-2.md](../docs/engineering/ARCHITECTURE-2.md#database-schema-er-diagram) for the full ER diagram.
