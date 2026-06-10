# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Upload & Ingest API routes.

Provides presigned URL generation for S3 uploads and SSE-based
progress streaming as EventBridge → Lambda processes each file.
"""

import json
import os
import uuid
from datetime import datetime

import boto3
from botocore.config import Config as BotoConfig
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from db import get_conn
from pipeline.config import get_boto3_session

router = APIRouter(prefix="/api/ingest", tags=["Ingest"])

# Load S3 inbox config from deploy output or env
_S3_CONFIG_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "deploy", "s3_inbox_config.json"
)

def _get_s3_config() -> dict:
    if os.environ.get("INGEST_BUCKET"):
        return {
            "bucket_name": os.environ["INGEST_BUCKET"],
            "region": os.environ.get("AWS_REGION_NAME", "us-west-2"),
            "input_prefix": os.environ.get("S3_INPUT_PREFIX", "input/"),
            "processed_prefix": os.environ.get("S3_PROCESSED_PREFIX", "processed/"),
        }
    if os.path.exists(_S3_CONFIG_PATH):
        with open(_S3_CONFIG_PATH) as f:
            return json.load(f)
    raise HTTPException(
        status_code=503,
        detail="S3 inbox not configured. Run deploy/deploy_s3_inbox.py first.",
    )


# --- Schemas ---

class PresignRequest(BaseModel):
    filenames: list[str]


class PresignResponse(BaseModel):
    batch_id: str
    bucket: str
    prefix: str
    urls: list[dict]


class StartBatchRequest(BaseModel):
    batch_id: str
    file_count: int


# --- Batch status table bootstrap ---

_BATCH_TABLE_SQL = """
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
"""


def _ensure_batch_tables():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(_BATCH_TABLE_SQL)
        conn.commit()


_tables_initialized = False


def _init_tables():
    global _tables_initialized
    if not _tables_initialized:
        _ensure_batch_tables()
        _tables_initialized = True


# --- Routes ---

@router.post("/presign", response_model=PresignResponse)
def generate_presigned_urls(req: PresignRequest):
    """Generate presigned PUT URLs for uploading invoice JSON files to S3."""
    if len(req.filenames) > 1000:
        raise HTTPException(status_code=400, detail="Maximum 1000 files per batch")
    if not req.filenames:
        raise HTTPException(status_code=400, detail="At least one filename required")

    for name in req.filenames:
        if not name.endswith(".json"):
            raise HTTPException(status_code=400, detail=f"Only .json files accepted: {name}")

    config = _get_s3_config()
    batch_id = f"batch_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    prefix = f"{config['input_prefix']}{batch_id}/"

    region = config["region"]
    s3 = get_boto3_session().client(
        "s3",
        region_name=region,
        endpoint_url=f"https://s3.{region}.amazonaws.com",
        config=BotoConfig(signature_version="s3v4"),
    )

    urls = []
    for filename in req.filenames:
        key = f"{prefix}{filename}"
        url = s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": config["bucket_name"], "Key": key, "ContentType": "application/json"},
            ExpiresIn=3600,
        )
        urls.append({"filename": filename, "url": url, "key": key})

    _init_tables()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ingest_batches (batch_id, total_files, status, s3_prefix) VALUES (%s, %s, %s, %s)",
                (batch_id, len(req.filenames), "uploading", prefix),
            )
            for item in urls:
                cur.execute(
                    "INSERT INTO ingest_batch_files (batch_id, filename, s3_key, status) VALUES (%s, %s, %s, %s)",
                    (batch_id, item["filename"], item["key"], "pending"),
                )
        conn.commit()

    return PresignResponse(
        batch_id=batch_id,
        bucket=config["bucket_name"],
        prefix=prefix,
        urls=urls,
    )


@router.post("/{batch_id}/start")
def start_batch(batch_id: str, req: StartBatchRequest):
    """Mark batch as started — Lambda (triggered by EventBridge) handles all processing."""
    _init_tables()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE ingest_batches SET status = 'processing', files_uploaded = %s, updated_at = now() WHERE batch_id = %s",
                (req.file_count, batch_id),
            )
        conn.commit()

    return {"batch_id": batch_id, "status": "processing"}




@router.get("/{batch_id}/status")
def get_batch_status(batch_id: str):
    """Get current batch processing status."""
    _init_tables()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM ingest_batches WHERE batch_id = %s", (batch_id,))
            batch = cur.fetchone()
            if not batch:
                raise HTTPException(status_code=404, detail="Batch not found")

            cols = [desc[0] for desc in cur.description]
            batch_dict = dict(zip(cols, batch))

            cur.execute(
                "SELECT filename, status, invoices_count, pairs_flagged, error_message, started_at, completed_at FROM ingest_batch_files WHERE batch_id = %s ORDER BY id",
                (batch_id,),
            )
            file_cols = [desc[0] for desc in cur.description]
            files = [dict(zip(file_cols, row)) for row in cur.fetchall()]

    batch_dict["files"] = files
    # Serialize timestamps
    for key in ("created_at", "updated_at"):
        if batch_dict.get(key):
            batch_dict[key] = batch_dict[key].isoformat()
    for f in files:
        for key in ("started_at", "completed_at"):
            if f.get(key):
                f[key] = f[key].isoformat()

    return batch_dict


@router.get("/{batch_id}/stream")
async def stream_batch_status(batch_id: str):
    """SSE endpoint streaming batch progress in real-time."""
    import asyncio
    import time

    _init_tables()

    async def event_generator():
        last_state = None
        stale_count = 0

        while True:
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM ingest_batches WHERE batch_id = %s", (batch_id,))
                    batch = cur.fetchone()
                    if not batch:
                        yield f"data: {json.dumps({'error': 'Batch not found'})}\n\n"
                        return

                    cols = [desc[0] for desc in cur.description]
                    batch_dict = dict(zip(cols, batch))

                    cur.execute(
                        "SELECT filename, status, invoices_count, pairs_flagged, error_message FROM ingest_batch_files WHERE batch_id = %s ORDER BY id",
                        (batch_id,),
                    )
                    file_cols = [desc[0] for desc in cur.description]
                    files = [dict(zip(file_cols, row)) for row in cur.fetchall()]

            state = {
                "batch_id": batch_dict["batch_id"],
                "status": batch_dict["status"],
                "total_files": batch_dict["total_files"],
                "files_uploaded": batch_dict["files_uploaded"],
                "files_embedded": batch_dict["files_embedded"],
                "files_inserted": batch_dict["files_inserted"],
                "files_pass1": batch_dict["files_pass1"],
                "files_pass2": batch_dict["files_pass2"],
                "files_complete": batch_dict["files_complete"],
                "pairs_flagged": batch_dict["pairs_flagged"],
                "files": files,
            }

            state_json = json.dumps(state, default=str)

            if state_json != last_state:
                yield f"data: {state_json}\n\n"
                last_state = state_json
                stale_count = 0
            else:
                stale_count += 1

            if batch_dict["status"] in ("complete", "error"):
                yield f"data: {json.dumps({'done': True, **state})}\n\n"
                return

            # Timeout after 10 minutes of no change
            if stale_count > 300:
                yield f"data: {json.dumps({'error': 'Timeout — no progress in 10 minutes', **state})}\n\n"
                return

            await asyncio.sleep(2)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/batches")
def list_batches(limit: int = 20):
    """List recent ingest batches."""
    _init_tables()
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT batch_id, total_files, files_complete, pairs_flagged, status, s3_prefix, created_at FROM ingest_batches ORDER BY created_at DESC LIMIT %s",
                (limit,),
            )
            cols = [desc[0] for desc in cur.description]
            rows = [dict(zip(cols, row)) for row in cur.fetchall()]

    for row in rows:
        if row.get("created_at"):
            row["created_at"] = row["created_at"].isoformat()
    return {"batches": rows}


# --- Ingest Log (all ingestion events regardless of source) ---

_INGEST_LOG_TABLE_SQL = """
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
"""

_log_table_initialized = False


def _init_log_table():
    global _log_table_initialized
    if not _log_table_initialized:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(_INGEST_LOG_TABLE_SQL)
            conn.commit()
        _log_table_initialized = True


@router.get("/log")
def get_ingest_log(limit: int = 100, offset: int = 0, source: str | None = None):
    """
    Return the ingest activity log — all files processed regardless of source.
    Supports filtering by source ('ui_upload' or 'direct_s3').
    """
    _init_log_table()
    with get_conn() as conn:
        with conn.cursor() as cur:
            if source:
                cur.execute(
                    "SELECT id, s3_key, bucket, filename, source, invoices_count, pairs_flagged, duration_ms, status, error_message, processed_at FROM ingest_log WHERE source = %s ORDER BY processed_at DESC LIMIT %s OFFSET %s",
                    (source, limit, offset),
                )
            else:
                cur.execute(
                    "SELECT id, s3_key, bucket, filename, source, invoices_count, pairs_flagged, duration_ms, status, error_message, processed_at FROM ingest_log ORDER BY processed_at DESC LIMIT %s OFFSET %s",
                    (limit, offset),
                )
            cols = [desc[0] for desc in cur.description]
            rows = [dict(zip(cols, row)) for row in cur.fetchall()]

            # Get totals
            cur.execute("SELECT count(*) FROM ingest_log")
            total = cur.fetchone()[0]

            cur.execute("SELECT count(*), coalesce(sum(invoices_count), 0), coalesce(sum(pairs_flagged), 0) FROM ingest_log")
            agg = cur.fetchone()

    for row in rows:
        if row.get("processed_at"):
            row["processed_at"] = row["processed_at"].isoformat()

    return {
        "entries": rows,
        "total": total,
        "summary": {
            "total_files_processed": agg[0],
            "total_invoices": int(agg[1]),
            "total_pairs_flagged": int(agg[2]),
        },
    }
