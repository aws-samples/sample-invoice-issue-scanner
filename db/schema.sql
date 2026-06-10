-- Invoice Review System — Database Schema
-- Requires: Aurora PostgreSQL 16+ with pgvector extension

CREATE EXTENSION IF NOT EXISTS vector;

-- Enriched invoice records (output of Stage 0 preprocessing)
CREATE TABLE IF NOT EXISTS invoices (
    invoice_id          TEXT PRIMARY KEY,
    invoice_num         TEXT NOT NULL,
    vendor_raw          TEXT,
    vendor_normalized   TEXT NOT NULL,
    site_id             TEXT NOT NULL,
    site_address        TEXT,
    invoice_date        DATE NOT NULL,
    service_date        DATE,
    amount              NUMERIC(10, 2) NOT NULL,
    status              TEXT DEFAULT 'PENDING',
    customer_responsible BOOLEAN DEFAULT FALSE,
    work_orders         TEXT[],
    gl_codes_distinct   TEXT[],
    description_raw     TEXT,
    description_cleaned TEXT,
    line_items          JSONB,
    keyword_tags        JSONB,
    labor_summary       JSONB,
    materials           JSONB,
    extraction_confidence NUMERIC(3, 2),
    embedding           vector(1024),
    date_ingested       TIMESTAMPTZ DEFAULT now()
);

-- HNSW index for fast cosine similarity search
CREATE INDEX IF NOT EXISTS idx_invoices_embedding
    ON invoices USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- B-tree indexes for filtering before vector search
CREATE INDEX IF NOT EXISTS idx_invoices_vendor_site
    ON invoices (vendor_normalized, site_id);

CREATE INDEX IF NOT EXISTS idx_invoices_date
    ON invoices (invoice_date);

CREATE INDEX IF NOT EXISTS idx_invoices_status
    ON invoices (status);

-- Cached Pass 2 analysis results
CREATE TABLE IF NOT EXISTS similarity_results (
    id                  SERIAL PRIMARY KEY,
    invoice_id_1        TEXT NOT NULL REFERENCES invoices(invoice_id),
    invoice_id_2        TEXT NOT NULL REFERENCES invoices(invoice_id),
    pass1_score         NUMERIC(4, 3),
    pass2_score         NUMERIC(4, 3),
    overview            TEXT,
    similarities        JSONB,
    differences         JSONB,
    conclusion          TEXT,
    recommendation      TEXT DEFAULT 'FLAG_FOR_REVIEW',
    analyzed_at         TIMESTAMPTZ DEFAULT now(),
    model_id            TEXT,
    UNIQUE (invoice_id_1, invoice_id_2)
);

CREATE INDEX IF NOT EXISTS idx_similarity_pair
    ON similarity_results (invoice_id_1, invoice_id_2);

CREATE INDEX IF NOT EXISTS idx_similarity_score
    ON similarity_results (pass2_score DESC);
