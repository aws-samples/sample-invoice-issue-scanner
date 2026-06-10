# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Remove TEST- invoices and their similarity results from Aurora.

Deletes all invoices with IDs starting with 'TEST-' and any
similarity_results and ingest_log rows that reference them.
Use this to reset the database for repeated upload testing.

Usage:
    uv run python db/seed/reset_test_invoices.py
    uv run python db/seed/reset_test_invoices.py --dry-run      # Preview without deleting
    uv run python db/seed/reset_test_invoices.py --include-log   # Also clear ingest_log entries
"""

import argparse
import json
import sys
from pathlib import Path

import boto3
import psycopg2

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from pipeline.config import get_boto3_session, load_aurora_config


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


def reset_test(dry_run: bool = False, include_log: bool = False):
    prefix = "TEST-"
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

        print(f"Found {len(invoices)} test invoices to remove:\n")
        print(f"  {'ID':<10} {'Invoice #':<14} {'Vendor':<26} {'Amount':>10}")
        print(f"  {'-'*10} {'-'*14} {'-'*26} {'-'*10}")
        for inv_id, inv_num, vendor, amount in invoices:
            print(f"  {inv_id:<10} {inv_num:<14} {vendor:<26} ${amount:>9,.2f}")

        invoice_ids = [row[0] for row in invoices]

        # Find related similarity results
        cur.execute(
            """SELECT COUNT(*) FROM similarity_results
               WHERE invoice_id_1 = ANY(%s) OR invoice_id_2 = ANY(%s)""",
            (invoice_ids, invoice_ids),
        )
        sim_count = cur.fetchone()[0]
        print(f"\n  + {sim_count} related similarity_results rows")

        # Check ingest_log
        log_count = 0
        if include_log:
            cur.execute("SELECT to_regclass('ingest_log')")
            if cur.fetchone()[0]:
                cur.execute(
                    "SELECT COUNT(*) FROM ingest_log WHERE filename LIKE '%test_upload%'",
                )
                log_count = cur.fetchone()[0]
                print(f"  + {log_count} ingest_log entries (test upload files)")

        # Check batch tables
        batch_count = 0
        cur.execute("SELECT to_regclass('ingest_batches')")
        if cur.fetchone()[0]:
            cur.execute("SELECT COUNT(*) FROM ingest_batches")
            batch_count = cur.fetchone()[0]
            if include_log:
                print(f"  + {batch_count} ingest_batches rows")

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

        # Delete log entries if requested
        log_deleted = 0
        batch_deleted = 0
        if include_log:
            cur.execute("SELECT to_regclass('ingest_log')")
            if cur.fetchone()[0]:
                cur.execute("DELETE FROM ingest_log WHERE filename LIKE '%test_upload%'")
                log_deleted = cur.rowcount

            cur.execute("SELECT to_regclass('ingest_batch_files')")
            if cur.fetchone()[0]:
                cur.execute("DELETE FROM ingest_batch_files")
                cur.execute("DELETE FROM ingest_batches")
                batch_deleted = cur.rowcount

    conn.commit()
    conn.close()

    print(f"\n[OK] Removed:")
    print(f"     {inv_deleted} invoices")
    print(f"     {sim_deleted} similarity results")
    if include_log:
        print(f"     {log_deleted} ingest_log entries")
        print(f"     {batch_deleted} batch tracking entries")
    print("     Dashboard will no longer show these entries.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Remove TEST- invoices from Aurora for re-testing")
    parser.add_argument("--dry-run", action="store_true", help="Preview what would be deleted")
    parser.add_argument("--include-log", action="store_true", help="Also clear ingest_log and batch tables")
    args = parser.parse_args()

    reset_test(args.dry_run, args.include_log)
