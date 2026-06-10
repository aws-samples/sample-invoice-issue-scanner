# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Watch S3 inbox for new invoice JSON files, process them, and move to processed/.

Polls s3://bucket/input/ every N seconds. When a new .json file appears:
1. Downloads it
2. Embeds each invoice description via Amazon Bedrock (Amazon Titan)
3. Inserts into Amazon Aurora (upsert)
4. Runs the two-pass detection pipeline
5. Moves the file from input/ to processed/

Usage:
    uv run python scripts/watch_inbox.py
    uv run python scripts/watch_inbox.py --interval 5     # Poll every 5 seconds
    uv run python scripts/watch_inbox.py --once           # Process once and exit (no polling)
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).parent.parent))
from pipeline.config import AWS_REGION, EMBEDDING_MODEL_ID, load_aurora_config

S3_CONFIG_PATH = Path(__file__).parent.parent / "deploy" / "s3_inbox_config.json"


def get_s3_config():
    if not S3_CONFIG_PATH.exists():
        print(f"Error: {S3_CONFIG_PATH} not found.")
        print("Run: uv run python deploy/deploy_s3_inbox.py")
        sys.exit(1)
    return json.loads(S3_CONFIG_PATH.read_text())


def get_db_connection():
    import psycopg2
    config = load_aurora_config()
    sm_client = boto3.client("secretsmanager", region_name=config["region"])
    secret = json.loads(
        sm_client.get_secret_value(SecretId=config["secret_arn"])["SecretString"]
    )
    return psycopg2.connect(
        host=config["cluster_endpoint"],
        port=config["port"],
        dbname=config["database"],
        user=secret["username"],
        password=secret["password"],
        sslmode="require",
    )


def generate_embedding(bedrock_client, text: str) -> list[float]:
    response = bedrock_client.invoke_model(
        modelId=EMBEDDING_MODEL_ID,
        contentType="application/json",
        accept="application/json",
        body=json.dumps({"inputText": text, "dimensions": 1024, "normalize": True}),
    )
    return json.loads(response["body"].read())["embedding"]


def process_file(s3_client, bucket: str, key: str, bedrock, conn):
    """Download, embed, insert, and move a single JSON file."""
    from psycopg2.extras import execute_values

    filename = key.split("/")[-1]
    print(f"\n  [{datetime.now().strftime('%H:%M:%S')}] Processing: {filename}")

    # Download
    response = s3_client.get_object(Bucket=bucket, Key=key)
    data = json.loads(response["Body"].read())
    invoices = data.get("invoices", [])

    if not invoices:
        print(f"    No invoices found in {filename} — skipping.")
        return 0

    print(f"    Found {len(invoices)} invoices")

    # Embed and insert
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
        print(f"    Embedding {inv['invoice_id']}...", end=" ", flush=True)
        embedding = generate_embedding(bedrock, inv["description_cleaned"])
        print("done")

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
    print(f"    Inserted {len(rows)} invoices into Aurora")

    return len(rows)


def move_to_processed(s3_client, bucket: str, key: str, processed_prefix: str):
    """Move file from input/ to processed/."""
    filename = key.split("/")[-1]
    new_key = f"{processed_prefix}{filename}"
    s3_client.copy_object(Bucket=bucket, CopySource=f"{bucket}/{key}", Key=new_key)
    s3_client.delete_object(Bucket=bucket, Key=key)
    print(f"    Moved to {new_key}")


def run_pipeline():
    """Run the detection pipeline."""
    import subprocess
    print("  [Pipeline] Running two-pass detection...", flush=True)
    result = subprocess.run(
        [sys.executable, "-m", "pipeline.engine_c.orchestrator"],
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        print("  [Pipeline] Complete — check the Dashboard for new flagged pairs.")
    else:
        print(f"  [Pipeline] Error:\n{result.stderr[:500]}")


def poll(interval: int, once: bool):
    config = get_s3_config()
    bucket = config["bucket_name"]
    input_prefix = config["input_prefix"]
    processed_prefix = config["processed_prefix"]

    s3 = boto3.client("s3", region_name=config["region"])
    bedrock = boto3.client("bedrock-runtime", region_name=AWS_REGION)
    conn = get_db_connection()

    print(f"Watching s3://{bucket}/{input_prefix}")
    print(f"Interval: {'once' if once else f'every {interval}s'}")
    print(f"Processed files move to: s3://{bucket}/{processed_prefix}")
    print("-" * 60)

    while True:
        try:
            response = s3.list_objects_v2(Bucket=bucket, Prefix=input_prefix)
            objects = [
                obj for obj in response.get("Contents", [])
                if obj["Key"].endswith(".json") and obj["Key"] != input_prefix
            ]

            if objects:
                total_inserted = 0
                for obj in objects:
                    count = process_file(s3, bucket, obj["Key"], bedrock, conn)
                    move_to_processed(s3, bucket, obj["Key"], processed_prefix)
                    total_inserted += count

                if total_inserted > 0:
                    run_pipeline()

            if once:
                if not objects:
                    print("  No files found in input/. Nothing to process.")
                break

            time.sleep(interval)

        except KeyboardInterrupt:
            print("\n\nStopped watching.")
            break
        except Exception as e:
            print(f"\n  [Error] {e}")
            if once:
                break
            time.sleep(interval)

    conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Watch S3 inbox for new invoice files")
    parser.add_argument("--interval", type=int, default=10, help="Poll interval in seconds (default: 10)")
    parser.add_argument("--once", action="store_true", help="Process current files and exit (no polling)")
    args = parser.parse_args()

    poll(args.interval, args.once)
