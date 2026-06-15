# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Embed invoice descriptions via Amazon Bedrock (Amazon Titan) and seed into Amazon Aurora PostgreSQL.

Usage:
    uv run python db/seed/embed_and_seed.py              # Full: schema + embed + insert
    uv run python db/seed/embed_and_seed.py --schema-only  # Only apply schema
    uv run python db/seed/embed_and_seed.py --skip-embed   # Insert with null embeddings (for testing)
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

INVOICES_PATH = Path(__file__).parent / "invoices_generated.json"
SCHEMA_PATH = Path(__file__).parent.parent / "schema.sql"


def get_db_connection():
    """Connect to Aurora using credentials from Secrets Manager."""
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


def apply_schema(conn):
    """Apply database schema, run migrations, and clear existing seed data."""
    print("[Schema] Applying schema...")
    schema_sql = SCHEMA_PATH.read_text()
    migrations_dir = SCHEMA_PATH.parent / "migrations"
    with conn.cursor() as cur:
        cur.execute(schema_sql)
        # Apply migrations in order
        if migrations_dir.exists():
            for migration in sorted(migrations_dir.glob("*.sql")):
                cur.execute(migration.read_text())
        # Truncate all tables (safe now that migrations have run)
        cur.execute("TRUNCATE similarity_results, ingest_log, invoices CASCADE;")
    conn.commit()
    print("[Schema] Done (tables truncated).")


def generate_embedding(bedrock_client, text: str) -> list[float]:
    """Call Amazon Bedrock (Amazon Titan Text Embeddings v2) for a single text."""
    response = bedrock_client.invoke_model(
        modelId=EMBEDDING_MODEL_ID,
        contentType="application/json",
        accept="application/json",
        body=json.dumps({
            "inputText": text,
            "dimensions": 1024,
            "normalize": True,
        }),
    )
    result = json.loads(response["body"].read())
    return result["embedding"]


def seed_invoices(conn, invoices: list, skip_embed: bool = False):
    """Insert invoices into the database with embeddings."""
    bedrock_client = None
    if not skip_embed:
        bedrock_client = get_boto3_session().client("bedrock-runtime", region_name=AWS_REGION)

    print(f"[Seed] Inserting {len(invoices)} invoices...")
    embedded_count = 0
    errors = []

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
    for i, inv in enumerate(invoices):
        embedding = None
        if not skip_embed and inv.get("description_cleaned"):
            try:
                embedding = generate_embedding(bedrock_client, inv["description_cleaned"])
                embedded_count += 1
                if embedded_count % 10 == 0:
                    print(f"  Embedded {embedded_count}/{len(invoices)}...")
            except Exception as e:
                errors.append(f"{inv['invoice_id']}: {e}")
                # Throttle on rate limit
                if "ThrottlingException" in str(e):
                    time.sleep(2)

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

    print(f"[Seed] Inserted {len(rows)} invoices, {embedded_count} embedded.")
    if errors:
        print(f"[Seed] {len(errors)} embedding errors:")
        for err in errors[:5]:
            print(f"  - {err}")


def main():
    parser = argparse.ArgumentParser(description="Embed and seed invoices into Aurora")
    parser.add_argument("--schema-only", action="store_true", help="Only apply schema")
    parser.add_argument("--skip-embed", action="store_true", help="Skip embedding generation")
    args = parser.parse_args()

    print("\n=== Embed and Seed ===\n")

    conn = get_db_connection()
    print("[DB] Connected to Aurora.")

    apply_schema(conn)

    if args.schema_only:
        conn.close()
        print("\n=== Schema applied. Done. ===")
        return

    if not INVOICES_PATH.exists():
        print(f"[Error] {INVOICES_PATH} not found.")
        print(f"  Run: uv run python db/seed/generate_invoices.py")
        conn.close()
        sys.exit(1)

    data = json.loads(INVOICES_PATH.read_text())
    invoices = data["invoices"]

    start = time.time()
    seed_invoices(conn, invoices, skip_embed=args.skip_embed)
    elapsed = time.time() - start

    conn.close()
    print(f"\n=== Done in {elapsed:.1f}s ===")


if __name__ == "__main__":
    main()
