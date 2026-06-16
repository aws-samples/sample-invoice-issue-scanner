# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Remove all evaluation invoices (CUSTOM-*) and their similarity results from Aurora.

This is a clean-slate reset — run before re-loading eval invoices to ensure
no stale embeddings or similarity results carry over between eval iterations.

Usage:
    uv run python evals/golden_set/reset_eval_invoices.py
    uv run python evals/golden_set/reset_eval_invoices.py --dry-run
"""

import argparse
import json
import sys
from pathlib import Path

import psycopg2

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from pipeline.config import get_boto3_session, load_aurora_config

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


def reset_eval_data(conn, dry_run: bool = False):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM similarity_results WHERE invoice_id_1 LIKE %s OR invoice_id_2 LIKE %s",
            (f"{EVAL_ID_PREFIX}%", f"{EVAL_ID_PREFIX}%"),
        )
        result_count = cur.fetchone()[0]

        cur.execute(
            "SELECT count(*) FROM invoices WHERE invoice_id LIKE %s",
            (f"{EVAL_ID_PREFIX}%",),
        )
        invoice_count = cur.fetchone()[0]

        print(f"Found {invoice_count} eval invoices and {result_count} related similarity results.")

        if dry_run:
            print("[DRY RUN] No changes made.")
            return

        if invoice_count == 0 and result_count == 0:
            print("Nothing to reset.")
            return

        cur.execute(
            "DELETE FROM similarity_results WHERE invoice_id_1 LIKE %s OR invoice_id_2 LIKE %s",
            (f"{EVAL_ID_PREFIX}%", f"{EVAL_ID_PREFIX}%"),
        )
        deleted_results = cur.rowcount

        cur.execute(
            "DELETE FROM invoices WHERE invoice_id LIKE %s",
            (f"{EVAL_ID_PREFIX}%",),
        )
        deleted_invoices = cur.rowcount

    conn.commit()
    print(f"Deleted {deleted_invoices} eval invoices and {deleted_results} similarity results.")


def main():
    parser = argparse.ArgumentParser(description="Reset eval invoices from Aurora DB")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be deleted without making changes",
    )
    args = parser.parse_args()

    conn = get_db_connection()
    print("[DB] Connected to Aurora.")

    try:
        reset_eval_data(conn, dry_run=args.dry_run)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
