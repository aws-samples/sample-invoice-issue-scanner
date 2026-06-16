# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Load evaluation invoices into Aurora for running the golden set evals.

These invoices (CUSTOM-001 through CUSTOM-012) are separate from the
seed data and are referenced by evals/golden_set/labeled_pairs.json.

Usage:
    uv run python evals/golden_set/load_eval_invoices.py
    uv run python evals/golden_set/load_eval_invoices.py --clean  # Remove eval invoices only
"""

import argparse
import json
import sys
import time
from pathlib import Path

import boto3
import psycopg2
from psycopg2.extras import execute_values

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from pipeline.config import (
    AWS_REGION,
    EMBEDDING_MODEL_ID,
    get_boto3_session,
    load_aurora_config,
)

EVAL_INVOICES_PATH = Path(__file__).parent / "eval_invoices.json"
EVAL_ID_PREFIX = "CUSTOM-"


def get_db_connection():
    config = load_aurora_config()
    sm_client = get_boto3_session().client("secretsmanager", region_name=config["region"])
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


def load_eval_invoices(conn, invoices: list):
    bedrock_client = get_boto3_session().client("bedrock-runtime", region_name=AWS_REGION)

    print(f"[Eval] Loading {len(invoices)} eval invoices...")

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
            date_ingested = now()
    """

    rows = []
    for inv in invoices:
        embedding = None
        if inv.get("description_cleaned"):
            embedding = generate_embedding(bedrock_client, inv["description_cleaned"])
            print(f"  Embedded {inv['invoice_id']}")

        embedding_str = f"[{','.join(str(x) for x in embedding)}]" if embedding else None

        rows.append((
            inv["invoice_id"],
            inv["invoice_num"],
            inv.get("vendor_raw"),
            inv["vendor_normalized"],
            inv["site_id"],
            inv.get("site_address"),
            inv["invoice_date"],
            inv.get("service_date"),
            inv["amount"],
            inv.get("status", "PENDING"),
            inv.get("customer_responsible", False),
            inv.get("work_orders", []),
            inv.get("gl_codes_distinct", []),
            inv.get("description_raw", ""),
            inv.get("description_cleaned", ""),
            json.dumps(inv.get("line_items", [])),
            json.dumps(inv.get("keyword_tags", {})),
            json.dumps(inv.get("labor_summary", {})),
            json.dumps(inv.get("materials", [])),
            inv.get("extraction_confidence", 0.90),
            embedding_str,
        ))

    with conn.cursor() as cur:
        execute_values(cur, insert_sql, rows, template="""(
            %s, %s, %s, %s, %s, %s, %s::date, %s::date,
            %s, %s, %s, %s::text[], %s::text[], %s, %s,
            %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb,
            %s, %s::vector
        )""")
    conn.commit()
    print(f"[Eval] Loaded {len(rows)} eval invoices with embeddings.")


def clean_eval_invoices(conn):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM similarity_results WHERE invoice_id_1 LIKE %s OR invoice_id_2 LIKE %s",
                    (f"{EVAL_ID_PREFIX}%", f"{EVAL_ID_PREFIX}%"))
        deleted_results = cur.rowcount
        cur.execute("DELETE FROM invoices WHERE invoice_id LIKE %s", (f"{EVAL_ID_PREFIX}%",))
        deleted_invoices = cur.rowcount
    conn.commit()
    print(f"[Eval] Removed {deleted_invoices} eval invoices and {deleted_results} related similarity results.")


def main():
    parser = argparse.ArgumentParser(description="Load/remove eval invoices")
    parser.add_argument("--clean", action="store_true", help="Remove eval invoices from DB")
    args = parser.parse_args()

    conn = get_db_connection()
    print("[DB] Connected to Aurora.")

    if args.clean:
        clean_eval_invoices(conn)
    else:
        data = json.loads(EVAL_INVOICES_PATH.read_text())
        invoices = data["invoices"]
        load_eval_invoices(conn, invoices)

    conn.close()


if __name__ == "__main__":
    main()
