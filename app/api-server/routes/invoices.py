# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Invoice data API routes.
"""

from fastapi import APIRouter, HTTPException, Query

from db import get_conn

router = APIRouter(prefix="/api", tags=["Invoices"])


@router.get("/invoices")
def list_invoices(
    vendor: str = Query(None),
    site: str = Query(None),
    status: str = Query(None),
    limit: int = Query(100, le=500),
):
    """List invoices with optional filters."""
    conditions = []
    params = []

    if vendor:
        conditions.append("vendor_normalized = %s")
        params.append(vendor)
    if site:
        conditions.append("site_id = %s")
        params.append(site)
    if status:
        conditions.append("status = %s")
        params.append(status)

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    query = f"""
        SELECT invoice_id, invoice_num, vendor_normalized, site_id,
               invoice_date, service_date, amount, status, work_orders
        FROM invoices
        {where}
        ORDER BY invoice_date DESC
        LIMIT %s
    """
    params.append(limit)

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            columns = [desc[0] for desc in cur.description]
            rows = [dict(zip(columns, row)) for row in cur.fetchall()]

    return {"total": len(rows), "invoices": rows}


@router.get("/invoices/{invoice_id}")
def get_invoice_detail(invoice_id: str):
    """Get full invoice details."""
    query = """
        SELECT invoice_id, invoice_num, vendor_raw, vendor_normalized,
               site_id, site_address, invoice_date, service_date,
               amount, status, customer_responsible, work_orders,
               gl_codes_distinct, description_raw, description_cleaned,
               line_items, keyword_tags, labor_summary, materials,
               extraction_confidence
        FROM invoices WHERE invoice_id = %s
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (invoice_id,))
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail=f"Invoice {invoice_id} not found")
            columns = [desc[0] for desc in cur.description]
            row = dict(zip(columns, cur.fetchone()))

    # Serialize dates
    for field in ["invoice_date", "service_date"]:
        if row.get(field) and hasattr(row[field], "isoformat"):
            row[field] = row[field].isoformat()

    return row


def _get_account_id() -> str:
    import os
    acct = os.environ.get("AWS_ACCOUNT_ID", "")
    if not acct:
        from pathlib import Path
        cfg_path = Path(__file__).parent.parent.parent.parent / "deploy" / "config.yaml"
        if cfg_path.exists():
            import yaml
            cfg = yaml.safe_load(cfg_path.read_text())
            acct = cfg.get("aws", {}).get("account_id", "")
    if not acct:
        try:
            import boto3
            acct = boto3.client("sts").get_caller_identity()["Account"]
        except Exception:
            pass
    return acct


@router.get("/health")
def health():
    """Health check endpoint."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM invoices")
            count = cur.fetchone()[0]

    return {"status": "ok", "invoice_count": count, "account_id": _get_account_id()}
