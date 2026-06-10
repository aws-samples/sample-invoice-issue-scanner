# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Lambda handler for S3 inbox ingestion.

Triggered by EventBridge when a new .json file lands in s3://bucket/input/.
Embeds invoice descriptions via Amazon Bedrock (Amazon Titan), inserts into Amazon Aurora,
runs the detection pipeline, and moves the file to processed/.

Environment variables (set by deploy script):
    AURORA_SECRET_ARN       - Secrets Manager ARN for DB credentials
    AURORA_CLUSTER_ENDPOINT - Aurora cluster endpoint
    AURORA_PORT             - DB port (default: 5432)
    AURORA_DATABASE         - DB name (default: invoices)
    AWS_REGION_NAME         - AWS region
    S3_PROCESSED_PREFIX     - Destination prefix (default: processed/)
"""

import json
import os
import sys
from pathlib import Path

import boto3
import psycopg2
from psycopg2.extras import execute_values

# Allow imports from project root when packaged in Lambda
sys.path.insert(0, str(Path(__file__).parent))

EMBEDDING_MODEL_ID = os.environ.get("EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v2:0")
REGION = os.environ.get("AWS_REGION_NAME", "us-west-2")
PROCESSED_PREFIX = os.environ.get("S3_PROCESSED_PREFIX", "processed/")

# Pipeline thresholds
PASS1_THRESHOLD = float(os.environ.get("PASS1_THRESHOLD", "0.50"))
PASS2_THRESHOLD = float(os.environ.get("PASS2_THRESHOLD", "0.85"))
LLM_MODEL_ID = os.environ.get("LLM_MODEL_ID", "us.anthropic.claude-sonnet-4-5-20250929-v1:0")


def get_db_connection():
    secret_arn = os.environ["AURORA_SECRET_ARN"]
    endpoint = os.environ["AURORA_CLUSTER_ENDPOINT"]
    port = int(os.environ.get("AURORA_PORT", "5432"))
    database = os.environ.get("AURORA_DATABASE", "invoices")

    # Extract region from secret ARN (arn:aws:secretsmanager:REGION:account:secret:name)
    secret_region = secret_arn.split(":")[3] if secret_arn.startswith("arn:") else REGION
    sm = boto3.client("secretsmanager", region_name=secret_region)
    secret = json.loads(sm.get_secret_value(SecretId=secret_arn)["SecretString"])

    return psycopg2.connect(
        host=endpoint,
        port=port,
        dbname=database,
        user=secret["username"],
        password=secret["password"],
        sslmode="require",
    )


def generate_embedding(bedrock, text):
    response = bedrock.invoke_model(
        modelId=EMBEDDING_MODEL_ID,
        contentType="application/json",
        accept="application/json",
        body=json.dumps({"inputText": text, "dimensions": 1024, "normalize": True}),
    )
    return json.loads(response["body"].read())["embedding"]


def insert_invoices(conn, bedrock, invoices):
    insert_sql = """
        INSERT INTO invoices (
            invoice_id, invoice_num, vendor_raw, vendor_normalized,
            site_id, site_address, invoice_date, service_date,
            amount, status, customer_responsible, work_orders,
            gl_codes_distinct, description_raw, description_cleaned,
            line_items, keyword_tags, labor_summary, materials,
            extraction_confidence, embedding
        ) VALUES %s
        ON CONFLICT (invoice_id) DO UPDATE SET
            description_cleaned = EXCLUDED.description_cleaned,
            embedding = EXCLUDED.embedding,
            status = EXCLUDED.status,
            date_ingested = now()
    """

    rows = []
    for inv in invoices:
        embedding = generate_embedding(bedrock, inv["description_cleaned"])
        rows.append((
            inv["invoice_id"],
            inv["invoice_num"],
            inv.get("vendor_raw", ""),
            inv["vendor_normalized"],
            inv["site_id"],
            inv.get("site_address", ""),
            inv["invoice_date"],
            inv.get("service_date"),
            inv["amount"],
            inv.get("status", "PENDING_APPROVAL"),
            inv.get("customer_responsible", False),
            inv.get("work_orders", []),
            inv.get("gl_codes_distinct", []),
            inv.get("description_raw", ""),
            inv["description_cleaned"],
            json.dumps(inv.get("line_items", [])),
            json.dumps(inv.get("keyword_tags", {})),
            json.dumps(inv.get("labor_summary", {})),
            json.dumps(inv.get("materials", [])),
            inv.get("extraction_confidence", 0.90),
            str(embedding),
        ))

    with conn.cursor() as cur:
        execute_values(cur, insert_sql, rows)
    conn.commit()
    return len(rows)


def run_detection(conn, bedrock, invoice_ids):
    """Run Pass 1 + Pass 2 for the newly inserted invoices."""
    flagged = []

    for invoice_id in invoice_ids:
        # Pass 1: find similar invoices via pgvector
        with conn.cursor() as cur:
            cur.execute("""
                SELECT b.invoice_id, 1 - (a.embedding <=> b.embedding) AS similarity
                FROM invoices a, invoices b
                WHERE a.invoice_id = %s
                  AND b.invoice_id != a.invoice_id
                  AND b.vendor_normalized = a.vendor_normalized
                  AND b.site_id = a.site_id
                  AND b.embedding IS NOT NULL
                  AND a.embedding IS NOT NULL
                  AND 1 - (a.embedding <=> b.embedding) >= %s
                ORDER BY similarity DESC
                LIMIT 10
            """, (invoice_id, PASS1_THRESHOLD))
            candidates = cur.fetchall()

        for candidate_id, cosine_score in candidates:
            # Check if already analyzed
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT 1 FROM similarity_results
                    WHERE (invoice_id_1 = %s AND invoice_id_2 = %s)
                       OR (invoice_id_1 = %s AND invoice_id_2 = %s)
                """, (invoice_id, candidate_id, candidate_id, invoice_id))
                if cur.fetchone():
                    continue

            # Pass 2: Claude analysis
            analysis = analyze_pair(conn, bedrock, invoice_id, candidate_id, cosine_score)
            if analysis:
                flagged.append(analysis)

    return flagged


def analyze_pair(conn, bedrock, id1, id2, cosine_score):
    """Run Claude analysis on a candidate pair."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT invoice_id, invoice_num, vendor_normalized, site_id, amount, description_cleaned FROM invoices WHERE invoice_id IN (%s, %s)",
            (id1, id2),
        )
        rows = cur.fetchall()

    if len(rows) < 2:
        return None

    inv_map = {r[0]: {"invoice_id": r[0], "invoice_num": r[1], "vendor": r[2], "site": r[3], "amount": float(r[4]), "description": r[5]} for r in rows}
    inv1, inv2 = inv_map[id1], inv_map[id2]

    prompt = f"""Compare these two invoices for potential duplicate billing. Return a JSON object with: similarityScore (0-1), overview, similarities (array of {{category, description}}), differences (array of {{field, invoice1, invoice2}}), conclusion, recommendation (FLAG_FOR_REVIEW, NEEDS_CLARIFICATION, or DISMISS).

Invoice 1 ({inv1['invoice_num']}, ${inv1['amount']:.2f}):
{inv1['description']}

Invoice 2 ({inv2['invoice_num']}, ${inv2['amount']:.2f}):
{inv2['description']}

Cosine similarity: {cosine_score:.3f}
Same vendor: {inv1['vendor']}, Same site: {inv1['site']}"""

    response = bedrock.converse(
        modelId=LLM_MODEL_ID,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": 2048, "temperature": 0.1},
    )

    text = response["output"]["message"]["content"][0]["text"]

    # Extract JSON from response
    try:
        start = text.index("{")
        end = text.rindex("}") + 1
        analysis = json.loads(text[start:end])
    except (ValueError, json.JSONDecodeError):
        return None

    ai_score = analysis.get("similarityScore", 0)

    # Save result
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO similarity_results (invoice_id_1, invoice_id_2, pass1_score, pass2_score, overview, similarities, differences, conclusion, recommendation, model_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (invoice_id_1, invoice_id_2) DO UPDATE SET
                pass2_score = EXCLUDED.pass2_score,
                overview = EXCLUDED.overview,
                similarities = EXCLUDED.similarities,
                differences = EXCLUDED.differences,
                conclusion = EXCLUDED.conclusion,
                recommendation = EXCLUDED.recommendation,
                analyzed_at = now()
        """, (
            id1, id2, cosine_score, ai_score,
            analysis.get("overview", ""),
            json.dumps(analysis.get("similarities", [])),
            json.dumps(analysis.get("differences", [])),
            analysis.get("conclusion", ""),
            analysis.get("recommendation", "DISMISS"),
            LLM_MODEL_ID,
        ))
    conn.commit()

    return {"pair": (id1, id2), "score": ai_score, "recommendation": analysis.get("recommendation")}


def move_to_processed(s3, bucket, key):
    """Move file from input/ to processed/."""
    filename = key.split("/")[-1]
    new_key = f"{PROCESSED_PREFIX}{filename}"
    s3.copy_object(Bucket=bucket, CopySource=f"{bucket}/{key}", Key=new_key)
    s3.delete_object(Bucket=bucket, Key=key)
    return new_key


def log_ingestion(conn, s3_key, bucket, invoices_count, pairs_flagged, duration_ms, status, error=None):
    """Write a row to ingest_log for every file processed, regardless of source."""
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('ingest_log')")
        if not cur.fetchone()[0]:
            cur.execute("""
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
                )
            """)
            cur.execute("CREATE INDEX IF NOT EXISTS idx_ingest_log_processed ON ingest_log(processed_at DESC)")
        filename = s3_key.split("/")[-1]
        parts = s3_key.split("/")
        source = "ui_upload" if len(parts) >= 3 and parts[1].startswith("batch_") else "direct_s3"
        cur.execute(
            "INSERT INTO ingest_log (s3_key, bucket, filename, source, invoices_count, pairs_flagged, duration_ms, status, error_message) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (s3_key, bucket, filename, source, invoices_count, pairs_flagged, duration_ms, status, error),
        )
    conn.commit()


def update_batch_status(conn, s3_key, step, invoices_count=0, pairs_flagged=0, error=None):
    """Update ingest_batch_files status if this file belongs to a tracked batch."""
    # Extract batch_id from key pattern: input/{batch_id}/{filename}
    parts = s3_key.split("/")
    if len(parts) < 3 or not parts[1].startswith("batch_"):
        return
    batch_id = parts[1]

    with conn.cursor() as cur:
        # Check if batch tracking tables exist
        cur.execute("SELECT to_regclass('ingest_batch_files')")
        if not cur.fetchone()[0]:
            return

        filename = parts[-1]

        if step == "started":
            cur.execute(
                "UPDATE ingest_batch_files SET status = 'processing', started_at = now() WHERE batch_id = %s AND filename = %s",
                (batch_id, filename),
            )
        elif step == "embedded":
            cur.execute(
                "UPDATE ingest_batch_files SET status = 'embedded', invoices_count = %s WHERE batch_id = %s AND filename = %s",
                (invoices_count, batch_id, filename),
            )
            cur.execute(
                "UPDATE ingest_batches SET files_embedded = files_embedded + 1, updated_at = now() WHERE batch_id = %s",
                (batch_id,),
            )
        elif step == "inserted":
            cur.execute(
                "UPDATE ingest_batch_files SET status = 'inserted' WHERE batch_id = %s AND filename = %s",
                (batch_id, filename),
            )
            cur.execute(
                "UPDATE ingest_batches SET files_inserted = files_inserted + 1, updated_at = now() WHERE batch_id = %s",
                (batch_id,),
            )
        elif step == "pass1":
            cur.execute(
                "UPDATE ingest_batch_files SET status = 'pass1' WHERE batch_id = %s AND filename = %s",
                (batch_id, filename),
            )
            cur.execute(
                "UPDATE ingest_batches SET files_pass1 = files_pass1 + 1, updated_at = now() WHERE batch_id = %s",
                (batch_id,),
            )
        elif step == "pass2":
            cur.execute(
                "UPDATE ingest_batch_files SET status = 'pass2' WHERE batch_id = %s AND filename = %s",
                (batch_id, filename),
            )
            cur.execute(
                "UPDATE ingest_batches SET files_pass2 = files_pass2 + 1, updated_at = now() WHERE batch_id = %s",
                (batch_id,),
            )
        elif step == "complete":
            cur.execute(
                "UPDATE ingest_batch_files SET status = 'complete', pairs_flagged = %s, completed_at = now() WHERE batch_id = %s AND filename = %s",
                (pairs_flagged, batch_id, filename),
            )
            cur.execute(
                "UPDATE ingest_batches SET files_complete = files_complete + 1, pairs_flagged = pairs_flagged + %s, updated_at = now() WHERE batch_id = %s",
                (pairs_flagged, batch_id),
            )
            # Check if batch is fully complete
            cur.execute(
                "SELECT total_files, files_complete FROM ingest_batches WHERE batch_id = %s",
                (batch_id,),
            )
            row = cur.fetchone()
            if row and row[1] + 1 >= row[0]:
                cur.execute(
                    "UPDATE ingest_batches SET status = 'complete', updated_at = now() WHERE batch_id = %s",
                    (batch_id,),
                )
        elif step == "error":
            cur.execute(
                "UPDATE ingest_batch_files SET status = 'error', error_message = %s, completed_at = now() WHERE batch_id = %s AND filename = %s",
                (error, batch_id, filename),
            )
            cur.execute(
                "UPDATE ingest_batches SET status = 'error', updated_at = now() WHERE batch_id = %s",
                (batch_id,),
            )

    conn.commit()


def lambda_handler(event, context):
    """
    EventBridge event handler.

    Event shape (S3 via EventBridge):
    {
        "detail": {
            "bucket": {"name": "..."},
            "object": {"key": "input/file.json"}
        }
    }
    """
    detail = event.get("detail", {})
    bucket = detail.get("bucket", {}).get("name")
    key = detail.get("object", {}).get("key")

    if not bucket or not key:
        return {"statusCode": 400, "body": "Missing bucket/key in event"}

    if not key.endswith(".json"):
        return {"statusCode": 200, "body": f"Skipping non-JSON file: {key}"}

    print(f"Processing: s3://{bucket}/{key}")

    import time as _time
    t_start = _time.time()

    s3 = boto3.client("s3", region_name=REGION)
    bedrock = boto3.client("bedrock-runtime", region_name=REGION)

    # Download and parse
    response = s3.get_object(Bucket=bucket, Key=key)
    data = json.loads(response["Body"].read())
    invoices = data.get("invoices", [])

    if not invoices:
        print(f"No invoices in file — skipping")
        move_to_processed(s3, bucket, key)
        return {"statusCode": 200, "body": "No invoices found"}

    print(f"Found {len(invoices)} invoices")

    # Connect to Aurora
    conn = get_db_connection()

    try:
        # Track batch progress
        update_batch_status(conn, key, "started")

        # Embed and insert
        count = insert_invoices(conn, bedrock, invoices)
        print(f"Inserted {count} invoices")
        update_batch_status(conn, key, "embedded", invoices_count=count)
        update_batch_status(conn, key, "inserted")

        # Run detection on new invoices
        invoice_ids = [inv["invoice_id"] for inv in invoices]
        update_batch_status(conn, key, "pass1")
        flagged = run_detection(conn, bedrock, invoice_ids)
        update_batch_status(conn, key, "pass2")
        print(f"Detection complete: {len(flagged)} pairs flagged")

        # Mark complete
        update_batch_status(conn, key, "complete", pairs_flagged=len(flagged))

        # Log to universal ingest_log
        duration_ms = int((_time.time() - t_start) * 1000)
        log_ingestion(conn, key, bucket, count, len(flagged), duration_ms, "complete")
    except Exception as e:
        duration_ms = int((_time.time() - t_start) * 1000)
        update_batch_status(conn, key, "error", error=str(e))
        log_ingestion(conn, key, bucket, 0, 0, duration_ms, "error", error=str(e))
        raise
    finally:
        conn.close()

    # Move to processed
    new_key = move_to_processed(s3, bucket, key)
    print(f"Moved to: {new_key}")

    return {
        "statusCode": 200,
        "body": json.dumps({
            "file": key,
            "invoices_inserted": count,
            "pairs_flagged": len(flagged),
            "flagged": flagged,
        }),
    }
