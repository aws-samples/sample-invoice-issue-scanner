# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Load custom invoices into Aurora, embed them, and run the detection pipeline.

This is the single command a builder runs to add their own invoices and see
them appear in the Dashboard with AI similarity analysis.

Usage:
    uv run python db/seed/load_custom_invoices.py
    uv run python db/seed/load_custom_invoices.py --file path/to/my_invoices.json
    uv run python db/seed/load_custom_invoices.py --skip-pipeline  # Insert only, don't run detection
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import boto3
import psycopg2
from psycopg2.extras import execute_values

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from pipeline.config import AWS_REGION, EMBEDDING_MODEL_ID, load_aurora_config

DEFAULT_FILE = Path(__file__).parent / "sample_custom_invoices.json"


def get_db_connection():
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


def load_invoices(file_path: Path, skip_pipeline: bool = False):
    data = json.loads(file_path.read_text())
    invoices = data["invoices"]
    print(f"Loading {len(invoices)} custom invoices from {file_path.name}")
    print(f"IDs: {[inv['invoice_id'] for inv in invoices]}\n")

    conn = get_db_connection()
    bedrock = boto3.client("bedrock-runtime", region_name=AWS_REGION)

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
        print(f"  Embedding {inv['invoice_id']} ({inv['invoice_num']})...", end=" ")
        embedding = generate_embedding(bedrock, inv["description_cleaned"])
        print("done")

        rows.append((
            inv["invoice_id"],
            inv["invoice_num"],
            inv["vendor_raw"],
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
    conn.close()

    print(f"\n[OK] {len(rows)} invoices inserted/updated in Aurora.")

    if not skip_pipeline:
        print("\n[Pipeline] Running two-pass detection...")
        result = subprocess.run(
            [sys.executable, "-m", "pipeline.engine_c.orchestrator"],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            print("[Pipeline] Complete. Check the Dashboard for new flagged pairs.")
        else:
            print(f"[Pipeline] Error:\n{result.stderr}")
    else:
        print("\n[Skipped] Pipeline not run. Run manually:")
        print("  uv run python -m pipeline.engine_c.orchestrator")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load custom invoices into Aurora and run detection")
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE, help="Path to invoices JSON file")
    parser.add_argument("--skip-pipeline", action="store_true", help="Insert only, don't run detection")
    args = parser.parse_args()

    if not args.file.exists():
        print(f"Error: File not found: {args.file}")
        sys.exit(1)

    load_invoices(args.file, args.skip_pipeline)
