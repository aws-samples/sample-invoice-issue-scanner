# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Engine C Orchestrator — Two-pass AI similarity detection.

Pass 1: pgvector cosine similarity (cheap, fast, filters ~85% of pairs)
Pass 2: Claude full analysis (expensive, only on Pass 1 survivors)

Usage:
    uv run python -m pipeline.engine_c.orchestrator --invoice-id INV-007
    uv run python -m pipeline.engine_c.orchestrator --all
    uv run python -m pipeline.engine_c.orchestrator --invoice-id INV-007 --pass1-only
"""

import argparse
import json
import sys
import time
from pathlib import Path

import psycopg2

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.config import PASS1_THRESHOLD, PASS2_THRESHOLD, get_boto3_session, get_db_connection_string, load_aurora_config
from pipeline.engine_c.pass1_embeddings import find_all_candidates, find_similar_invoices
from pipeline.engine_c.pass2_analysis import analyze_pair_with_retry


def get_connection():
    """Get a psycopg2 connection to Aurora."""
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


def get_invoice(conn, invoice_id: str) -> dict:
    """Fetch a single invoice record."""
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


def save_result(conn, result: dict):
    """Persist Pass 2 result to similarity_results table."""
    query = """
        INSERT INTO similarity_results (
            invoice_id_1, invoice_id_2, pass1_score, pass2_score,
            overview, similarities, differences, conclusion, recommendation, model_id
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (invoice_id_1, invoice_id_2) DO UPDATE SET
            pass1_score = EXCLUDED.pass1_score,
            pass2_score = EXCLUDED.pass2_score,
            overview = EXCLUDED.overview,
            similarities = EXCLUDED.similarities,
            differences = EXCLUDED.differences,
            conclusion = EXCLUDED.conclusion,
            recommendation = EXCLUDED.recommendation,
            model_id = EXCLUDED.model_id,
            analyzed_at = now()
    """
    with conn.cursor() as cur:
        cur.execute(query, (
            result.get("invoice_id_1"),
            result.get("invoice_id_2"),
            result.get("pass1_cosine_score"),
            result.get("similarityScore"),
            result.get("overview"),
            json.dumps(result.get("similarities", [])),
            json.dumps(result.get("differences", [])),
            result.get("conclusion"),
            result.get("recommendation"),
            result.get("model_id"),
        ))
    conn.commit()


def run_for_invoice(conn, invoice_id: str, pass1_only: bool = False):
    """Run the two-pass pipeline for a single invoice."""
    print(f"\n--- Processing {invoice_id} ---")

    # Pass 1
    candidates = find_similar_invoices(conn, invoice_id)
    print(f"Pass 1: Found {len(candidates)} candidates above {PASS1_THRESHOLD} threshold")

    for c in candidates:
        score = float(c["cosine_similarity"])
        print(f"  - {c['invoice_id']}: cosine similarity {score:.3f}")

    if pass1_only:
        return candidates

    if not candidates:
        print("Pass 2: No candidates to analyze. Done.")
        return []

    print(f"\nPass 2: Analyzing {len(candidates)} candidate(s) with Claude...")

    target_invoice = get_invoice(conn, invoice_id)
    results = []

    for candidate in candidates:
        candidate_invoice = get_invoice(conn, candidate["invoice_id"])
        cosine_score = float(candidate["cosine_similarity"])

        print(f"  Analyzing {invoice_id} vs {candidate['invoice_id']} (cosine={cosine_score:.3f})...", end=" ", flush=True)
        analysis = analyze_pair_with_retry(target_invoice, candidate_invoice, cosine_score)
        ai_score = analysis.get("similarityScore", 0)
        rec = analysis.get("recommendation", "N/A")
        print(f"AI score={ai_score}, recommendation={rec}")

        save_result(conn, analysis)
        results.append(analysis)

    flagged = sum(1 for r in results if r.get("similarityScore", 0) >= PASS2_THRESHOLD)
    print(f"\n{len(results)} results written. {flagged} flagged for review (AI score >= {PASS2_THRESHOLD}).")
    return results


def run_all(conn, pass1_only: bool = False):
    """Run pipeline for all candidate pairs in the database."""
    print("\n--- Finding all candidate pairs ---")
    candidates = find_all_candidates(conn)
    print(f"Pass 1: Found {len(candidates)} pairs above {PASS1_THRESHOLD} threshold")

    for c in candidates:
        print(f"  - {c['invoice_id_1']} vs {c['invoice_id_2']}: {float(c['cosine_similarity']):.3f}")

    if pass1_only:
        return candidates

    print(f"\nPass 2: Analyzing all {len(candidates)} candidates with Claude...")

    results = []
    flagged = 0
    for pair in candidates:
        inv1 = get_invoice(conn, pair["invoice_id_1"])
        inv2 = get_invoice(conn, pair["invoice_id_2"])
        cosine_score = float(pair["cosine_similarity"])

        print(f"  Analyzing {pair['invoice_id_1']} vs {pair['invoice_id_2']} (cosine={cosine_score:.3f})...", end=" ", flush=True)
        analysis = analyze_pair_with_retry(inv1, inv2, cosine_score)
        ai_score = analysis.get("similarityScore", 0)
        rec = analysis.get("recommendation", "N/A")
        print(f"AI score={ai_score}, recommendation={rec}")

        save_result(conn, analysis)
        results.append(analysis)
        if ai_score >= PASS2_THRESHOLD:
            flagged += 1

    print(f"\n{len(results)} results written to similarity_results table.")
    print(f"{flagged} flagged for review (AI score >= {PASS2_THRESHOLD}).")
    return results


def main():
    parser = argparse.ArgumentParser(description="Engine C: AI Similarity Detection")
    parser.add_argument("--invoice-id", type=str, help="Run for a specific invoice")
    parser.add_argument("--all", action="store_true", help="Run for all candidate pairs")
    parser.add_argument("--pass1-only", action="store_true", help="Only run Pass 1 (no Claude)")
    args = parser.parse_args()

    if not args.invoice_id and not args.all:
        parser.error("Specify --invoice-id or --all")

    conn = get_connection()
    print("[DB] Connected to Aurora.")

    start = time.time()

    if args.all:
        results = run_all(conn, pass1_only=args.pass1_only)
    else:
        results = run_for_invoice(conn, args.invoice_id, pass1_only=args.pass1_only)

    elapsed = time.time() - start
    conn.close()
    print(f"\nCompleted in {elapsed:.1f}s")


if __name__ == "__main__":
    main()
