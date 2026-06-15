# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Shared fixtures and utilities for the evaluation suite."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

EVALS_DIR = Path(__file__).parent
GOLDEN_SET_PATH = EVALS_DIR / "golden_set" / "labeled_pairs.json"
RESULTS_DIR = EVALS_DIR / "results"


def load_golden_set() -> list[dict]:
    """Load labeled pairs, excluding placeholder entries."""
    data = json.loads(GOLDEN_SET_PATH.read_text())
    return [
        p for p in data["pairs"]
        if not p.get("invoice_id_1", "").startswith("PLACEHOLDER")
    ]


def load_golden_set_all() -> list[dict]:
    """Load all pairs including placeholders (for schema validation)."""
    data = json.loads(GOLDEN_SET_PATH.read_text())
    return data["pairs"]


def get_pairs_by_label(label: str) -> list[dict]:
    """Filter golden set by label (duplicate/legitimate/ambiguous)."""
    return [p for p in load_golden_set() if p["label"] == label]


def get_pairs_by_category(category: str) -> list[dict]:
    """Filter golden set by category."""
    return [p for p in load_golden_set() if p.get("category") == category]


def ensure_results_dir():
    """Create results directory if it doesn't exist."""
    RESULTS_DIR.mkdir(exist_ok=True)
    return RESULTS_DIR


def get_db_connection():
    """Get a psycopg2 connection using pipeline config."""
    from pipeline.config import get_boto3_session, load_aurora_config
    import psycopg2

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


def get_invoice(conn, invoice_id: str) -> dict | None:
    """Fetch a single invoice record from the DB."""
    query = """
        SELECT invoice_id, invoice_num, vendor_normalized, site_id,
               invoice_date, service_date, amount, status, work_orders,
               gl_codes_distinct, description_cleaned
        FROM invoices WHERE invoice_id = %s
    """
    with conn.cursor() as cur:
        cur.execute(query, (invoice_id,))
        if cur.rowcount == 0:
            return None
        columns = [desc[0] for desc in cur.description]
        return dict(zip(columns, cur.fetchone()))


def compute_cosine_similarity(conn, id1: str, id2: str) -> float | None:
    """Compute cosine similarity between two invoices via pgvector."""
    query = """
        SELECT 1 - (a.embedding <=> b.embedding) AS cosine_similarity
        FROM invoices a, invoices b
        WHERE a.invoice_id = %s AND b.invoice_id = %s
            AND a.embedding IS NOT NULL AND b.embedding IS NOT NULL
    """
    with conn.cursor() as cur:
        cur.execute(query, (id1, id2))
        row = cur.fetchone()
        return float(row[0]) if row else None
