<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Embeddings: PostgreSQL vs MySQL Decision Guide

This document captures the guidance on vector embedding support across database engines, relevant to the invoice similarity pipeline.

---

## Current Architecture

The pipeline uses **pgvector** on Aurora PostgreSQL to compute cosine similarity directly in SQL:

```sql
1 - (a.embedding <=> b.embedding) AS cosine_similarity
```

This runs entirely inside the database — no data pulled to Python for the similarity calculation. The `invoices` table stores a `vector(1536)` column populated by Amazon Bedrock (Amazon Titan Embed v2).

---

## Aurora MySQL: No Vector Support (As of June 2026)

| Engine | Vector Status |
|--------|--------------|
| Aurora PostgreSQL | pgvector 0.8.0 — fully supported, actively enhanced by AWS |
| Aurora MySQL | No vector support, no public roadmap |
| Community MySQL 9.0 | Has native `VECTOR` type + `DISTANCE()` — but NOT available in Aurora |

AWS has not announced any plans to bring vector capabilities to Aurora MySQL. The architectural reason is that PostgreSQL's extension model allows deep integration of new types (pgvector), while MySQL's plugin system is not designed for this.

---

## If the Customer Requires MySQL

### Option 1: Compute Similarity in Python (Small Scale)

**Best for:** < 1,000 invoices

- Store embeddings as a JSON array or BLOB column in MySQL
- Fetch candidate pairs (pre-filtered by vendor + site_id) into Python
- Compute cosine similarity using numpy (~5 lines of code)
- No additional infrastructure

**Trade-off:** Full table scan + data transfer. Degrades above 1K invoices but fine for PoC/pilot volumes.

### Option 2: OpenSearch Serverless as Vector Sidecar

**Best for:** Production scale (10K+ invoices)

```
┌─────────────────────────────────────────────────────────┐
│  MySQL (Aurora)                                         │
│  ─────────────────                                     │
│  invoices table: invoice_id, vendor, site_id, amount,  │
│                  date, status, gl_codes, description    │
│  (all relational queries, CRUD, reporting)             │
└──────────────────────────┬──────────────────────────────┘
                           │ invoice_id (shared key)
┌──────────────────────────▼──────────────────────────────┐
│  OpenSearch Serverless (vector collection)              │
│  ─────────────────────────────────────────              │
│  document: { invoice_id, embedding[1536], vendor,      │
│              site_id }                                  │
│  (k-NN similarity search only)                         │
└─────────────────────────────────────────────────────────┘
```

**How it works:**

1. **Ingest** — new invoice lands → Lambda writes relational data to MySQL AND indexes embedding + invoice_id + filter fields into OpenSearch
2. **Pass 1** — query OpenSearch: "top-20 nearest vectors filtered by vendor + site_id" → returns invoice_ids with scores
3. **Pass 2** — fetch full invoice details from MySQL by invoice_id, pass pairs to Claude for LLM analysis
4. **Results** — write back to MySQL (similarity_results table)

The link between systems is just `invoice_id`. OpenSearch is a search index, not a source of truth — if you ever rebuild it, regenerate embeddings from MySQL data.

This is the same pattern **Amazon Bedrock Knowledge Bases** uses under the hood (it manages the OpenSearch collection for you).

### Option 3: Amazon S3 Vectors (Emerging)

AWS launched S3 Vectors which stores vectors in S3 and allows querying from Aurora PostgreSQL. May extend to Aurora MySQL in the future — not available today.

### Option 4: Keep a Small Aurora PostgreSQL for Vectors Only

- MySQL for all OLTP (invoices, reporting, CRUD)
- Tiny Aurora PostgreSQL instance solely for vector search
- Pipeline writes embeddings to PG, queries PG for Pass 1, joins back to MySQL for Pass 2

**Trade-off:** Two databases to manage, but zero code change to the similarity pipeline.

---

## Recommendation

| Scenario | Recommended Approach |
|----------|---------------------|
| Greenfield service (this project) | **Stay on Aurora PostgreSQL** — pgvector is working, no reason to switch |
| Customer mandates MySQL for compliance/ops | **OpenSearch Serverless sidecar** for production; Python-side cosine for pilot |
| Future scale (100K+ invoices) | OpenSearch or S3 Vectors regardless of relational engine — pgvector also needs HNSW indexes at this scale |

**Key point:** The invoice management DB is a standalone greenfield service. There is no technical requirement for it to be MySQL just because other enterprise systems use MySQL. PostgreSQL is the better fit for AI workloads today and for the foreseeable future.
