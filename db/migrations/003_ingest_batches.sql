-- Ingest batch tracking tables
-- Tracks upload batches and per-file processing status for the Upload UI

CREATE TABLE IF NOT EXISTS ingest_batches (
    batch_id TEXT PRIMARY KEY,
    total_files INT NOT NULL,
    files_uploaded INT DEFAULT 0,
    files_embedded INT DEFAULT 0,
    files_inserted INT DEFAULT 0,
    files_pass1 INT DEFAULT 0,
    files_pass2 INT DEFAULT 0,
    files_complete INT DEFAULT 0,
    pairs_flagged INT DEFAULT 0,
    status TEXT DEFAULT 'pending',
    s3_prefix TEXT,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ingest_batch_files (
    id SERIAL PRIMARY KEY,
    batch_id TEXT NOT NULL REFERENCES ingest_batches(batch_id),
    filename TEXT NOT NULL,
    s3_key TEXT,
    status TEXT DEFAULT 'pending',
    invoices_count INT DEFAULT 0,
    pairs_flagged INT DEFAULT 0,
    error_message TEXT,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ingest_batch_files_batch ON ingest_batch_files(batch_id);
CREATE INDEX IF NOT EXISTS idx_ingest_batches_status ON ingest_batches(status);
CREATE INDEX IF NOT EXISTS idx_ingest_batches_created ON ingest_batches(created_at DESC);

-- Universal ingest log — records every file processed regardless of source
CREATE TABLE IF NOT EXISTS ingest_log (
    id SERIAL PRIMARY KEY,
    s3_key TEXT NOT NULL,
    bucket TEXT,
    filename TEXT,
    source TEXT DEFAULT 'direct',
    invoices_count INT DEFAULT 0,
    pairs_flagged INT DEFAULT 0,
    duration_ms INT,
    status TEXT DEFAULT 'complete',
    error_message TEXT,
    processed_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ingest_log_processed ON ingest_log(processed_at DESC);
CREATE INDEX IF NOT EXISTS idx_ingest_log_source ON ingest_log(source);
