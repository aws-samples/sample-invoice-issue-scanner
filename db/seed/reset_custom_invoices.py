# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Remove custom invoices and their similarity results from Aurora.

Deletes all invoices with IDs starting with 'CUSTOM-' and any
similarity_results rows that reference them. Use this to reset
the database after a demo.

Usage:
    uv run python db/seed/reset_custom_invoices.py
    uv run python db/seed/reset_custom_invoices.py --prefix MY-   # Custom prefix
    uv run python db/seed/reset_custom_invoices.py --dry-run      # Preview without deleting
"""

import argparse
import json
import sys
from pathlib import Path

import boto3
import psycopg2

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from pipeline.config import load_aurora_config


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


def reset_custom(prefix: str, dry_run: bool = False):
    conn = get_db_connection()

    with conn.cursor() as cur:
        # Find matching invoices
        cur.execute(
            "SELECT invoice_id, invoice_num, vendor_normalized, amount FROM invoices WHERE invoice_id LIKE %s ORDER BY invoice_id",
            (f"{prefix}%",),
        )
        invoices = cur.fetchall()

        if not invoices:
            print(f"No invoices found with prefix '{prefix}'. Nothing to reset.")
            conn.close()
            return

        print(f"Found {len(invoices)} invoices to remove:\n")
        print(f"  {'ID':<14} {'Invoice #':<18} {'Vendor':<24} {'Amount':>10}")
        print(f"  {'─'*14} {'─'*18} {'─'*24} {'─'*10}")
        for inv_id, inv_num, vendor, amount in invoices:
            print(f"  {inv_id:<14} {inv_num:<18} {vendor:<24} ${amount:>9,.2f}")

        invoice_ids = [row[0] for row in invoices]

        # Find related similarity results
        cur.execute(
            """SELECT COUNT(*) FROM similarity_results
               WHERE invoice_id_1 = ANY(%s) OR invoice_id_2 = ANY(%s)""",
            (invoice_ids, invoice_ids),
        )
        sim_count = cur.fetchone()[0]
        print(f"\n  + {sim_count} related similarity_results rows")

        if dry_run:
            print("\n[DRY RUN] No changes made. Remove --dry-run to delete.")
            conn.close()
            return

        # Delete similarity results first (FK constraint)
        cur.execute(
            """DELETE FROM similarity_results
               WHERE invoice_id_1 = ANY(%s) OR invoice_id_2 = ANY(%s)""",
            (invoice_ids, invoice_ids),
        )
        sim_deleted = cur.rowcount

        # Delete invoices
        cur.execute(
            "DELETE FROM invoices WHERE invoice_id = ANY(%s)",
            (invoice_ids,),
        )
        inv_deleted = cur.rowcount

    conn.commit()
    conn.close()

    print(f"\n[OK] Removed {inv_deleted} invoices and {sim_deleted} similarity results.")
    print("     Dashboard will no longer show these entries.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Remove custom invoices from Aurora (post-demo reset)")
    parser.add_argument("--prefix", default="CUSTOM-", help="Invoice ID prefix to match (default: CUSTOM-)")
    parser.add_argument("--dry-run", action="store_true", help="Preview what would be deleted without actually deleting")
    args = parser.parse_args()

    reset_custom(args.prefix, args.dry_run)
