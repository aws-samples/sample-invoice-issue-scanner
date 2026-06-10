# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Pass 1: Embedding cosine similarity via pgvector.

Queries Aurora for invoices similar to the target, filtered by:
- Same vendor_normalized
- Same site_id
- GL codes containing HVAC/Maintenance keywords
- Within LOOKBACK_DAYS window
- Cosine similarity >= PASS1_THRESHOLD (default 0.50)
"""

import json
from datetime import date, timedelta

import psycopg2

from pipeline.config import GL_CODE_KEYWORDS, LOOKBACK_DAYS, PASS1_THRESHOLD


def find_similar_invoices(
    conn,
    invoice_id: str,
    threshold: float = None,
    lookback_days: int = None,
) -> list[dict]:
    """
    Find invoices similar to the given invoice using pgvector cosine distance.

    Returns list of candidates with their similarity scores, sorted descending.
    """
    threshold = threshold or PASS1_THRESHOLD
    lookback_days = lookback_days or LOOKBACK_DAYS
    cutoff_date = date.today() - timedelta(days=lookback_days)

    query = """
        WITH target AS (
            SELECT invoice_id, vendor_normalized, site_id, embedding
            FROM invoices
            WHERE invoice_id = %s AND embedding IS NOT NULL
        )
        SELECT
            i.invoice_id,
            i.invoice_num,
            i.vendor_normalized,
            i.site_id,
            i.invoice_date,
            i.amount,
            i.description_cleaned,
            i.work_orders,
            i.gl_codes_distinct,
            i.status,
            1 - (i.embedding <=> t.embedding) AS cosine_similarity
        FROM invoices i
        CROSS JOIN target t
        WHERE i.invoice_id != t.invoice_id
            AND i.vendor_normalized = t.vendor_normalized
            AND i.site_id = t.site_id
            AND i.embedding IS NOT NULL
            AND i.invoice_date >= %s
            AND 1 - (i.embedding <=> t.embedding) >= %s
        ORDER BY cosine_similarity DESC
        LIMIT 20;
    """

    with conn.cursor() as cur:
        cur.execute(query, (invoice_id, cutoff_date, threshold))
        columns = [desc[0] for desc in cur.description]
        results = [dict(zip(columns, row)) for row in cur.fetchall()]

    # Post-filter: at least one GL code must match HVAC/Maintenance keywords
    filtered = []
    for r in results:
        gl_codes = r.get("gl_codes_distinct") or []
        if any(kw.lower() in gc.lower() for gc in gl_codes for kw in GL_CODE_KEYWORDS):
            filtered.append(r)

    return filtered


def find_all_candidates(conn, threshold: float = None, lookback_days: int = None) -> list[dict]:
    """
    Find ALL invoice pairs above the Pass 1 threshold.
    Used to populate the dashboard with AI similarity candidates.
    """
    threshold = threshold or PASS1_THRESHOLD
    lookback_days = lookback_days or LOOKBACK_DAYS
    cutoff_date = date.today() - timedelta(days=lookback_days)

    query = """
        SELECT
            a.invoice_id AS invoice_id_1,
            b.invoice_id AS invoice_id_2,
            a.vendor_normalized,
            a.site_id,
            a.invoice_date AS date_1,
            b.invoice_date AS date_2,
            a.amount AS amount_1,
            b.amount AS amount_2,
            1 - (a.embedding <=> b.embedding) AS cosine_similarity
        FROM invoices a
        JOIN invoices b ON a.vendor_normalized = b.vendor_normalized
            AND a.site_id = b.site_id
            AND a.invoice_id < b.invoice_id
        WHERE a.embedding IS NOT NULL
            AND b.embedding IS NOT NULL
            AND a.invoice_date >= %s
            AND b.invoice_date >= %s
            AND 1 - (a.embedding <=> b.embedding) >= %s
        ORDER BY cosine_similarity DESC
        LIMIT 100;
    """

    with conn.cursor() as cur:
        cur.execute(query, (cutoff_date, cutoff_date, threshold))
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]
