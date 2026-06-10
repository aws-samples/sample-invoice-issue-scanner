# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
AI Similarity API routes.
"""

import json

import boto3
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from db import get_conn
from pipeline.config import LLM_MODEL_ID, AWS_REGION, PASS2_THRESHOLD, get_boto3_session
from pipeline.engine_c.orchestrator import get_invoice, save_result
from pipeline.engine_c.pass1_embeddings import find_all_candidates, find_similar_invoices
from pipeline.engine_c.pass2_analysis import analyze_pair_with_retry

router = APIRouter(prefix="/api/ai-similarity", tags=["AI Similarity"])


@router.get("/candidates")
def get_candidates():
    """Get all invoice pairs above the Pass 1 threshold with Pass 2 results (dashboard feed)."""
    with get_conn() as conn:
        candidates = find_all_candidates(conn)

        # Fetch all cached Pass 2 results
        with conn.cursor() as cur:
            cur.execute("""
                SELECT invoice_id_1, invoice_id_2, pass1_score, pass2_score, recommendation
                FROM similarity_results
            """)
            columns = [desc[0] for desc in cur.description]
            cached_results = {
                (row[0], row[1]): dict(zip(columns, row))
                for row in cur.fetchall()
            }

        # Also fetch invoice details for display
        all_ids = set()
        for c in candidates:
            all_ids.add(c["invoice_id_1"])
            all_ids.add(c["invoice_id_2"])

        invoice_details = {}
        if all_ids:
            placeholders = ",".join(["%s"] * len(all_ids))
            with conn.cursor() as cur:
                cur.execute(f"""
                    SELECT invoice_id, invoice_num, vendor_normalized, site_id,
                           invoice_date, amount, status, date_ingested
                    FROM invoices WHERE invoice_id IN ({placeholders})
                """, list(all_ids))
                columns = [desc[0] for desc in cur.description]
                for row in cur.fetchall():
                    d = dict(zip(columns, row))
                    invoice_details[d["invoice_id"]] = d

    pairs = []
    for c in candidates:
        id1, id2 = c["invoice_id_1"], c["invoice_id_2"]
        cached = cached_results.get((id1, id2)) or cached_results.get((id2, id1))
        inv1 = invoice_details.get(id1, {})
        inv2 = invoice_details.get(id2, {})

        pairs.append({
            "invoice_id_1": id1,
            "invoice_id_2": id2,
            "vendor": c["vendor_normalized"],
            "site": c["site_id"],
            "cosine_similarity": float(c["cosine_similarity"]),
            "ai_score": float(cached["pass2_score"]) if cached and cached.get("pass2_score") else None,
            "recommendation": cached["recommendation"] if cached else None,
            "inv1": {
                "invoiceNum": inv1.get("invoice_num", ""),
                "date": inv1["invoice_date"].isoformat() if inv1.get("invoice_date") and hasattr(inv1["invoice_date"], "isoformat") else str(inv1.get("invoice_date", "")),
                "amount": float(inv1["amount"]) if inv1.get("amount") else 0,
                "status": inv1.get("status", ""),
                "dateIngested": inv1["date_ingested"].isoformat() if inv1.get("date_ingested") and hasattr(inv1["date_ingested"], "isoformat") else "",
            },
            "inv2": {
                "invoiceNum": inv2.get("invoice_num", ""),
                "date": inv2["invoice_date"].isoformat() if inv2.get("invoice_date") and hasattr(inv2["invoice_date"], "isoformat") else str(inv2.get("invoice_date", "")),
                "amount": float(inv2["amount"]) if inv2.get("amount") else 0,
                "status": inv2.get("status", ""),
                "dateIngested": inv2["date_ingested"].isoformat() if inv2.get("date_ingested") and hasattr(inv2["date_ingested"], "isoformat") else "",
            },
        })

    flagged = [p for p in pairs if p["ai_score"] and p["ai_score"] >= PASS2_THRESHOLD]

    return {
        "total": len(pairs),
        "flagged_count": len(flagged),
        "pairs": pairs,
    }


@router.get("/{id1}/{id2}")
def get_similarity_analysis(id1: str, id2: str, force_rerun: bool = False):
    """
    Get AI similarity analysis for a pair of invoices.

    Returns cached result if available, otherwise runs Pass 2 live.
    """
    with get_conn() as conn:
        # Check for cached result
        if not force_rerun:
            cached = _get_cached_result(conn, id1, id2)
            if cached:
                return cached

        # Fetch invoice details
        inv1 = get_invoice(conn, id1)
        inv2 = get_invoice(conn, id2)

        if not inv1:
            raise HTTPException(status_code=404, detail=f"Invoice {id1} not found")
        if not inv2:
            raise HTTPException(status_code=404, detail=f"Invoice {id2} not found")

        # Run Pass 1 to get cosine score
        candidates = find_similar_invoices(conn, id1)
        cosine_score = None
        for c in candidates:
            if c["invoice_id"] == id2:
                cosine_score = float(c["cosine_similarity"])
                break

        if cosine_score is None:
            # Compute directly if not in candidate list
            cosine_score = _compute_cosine(conn, id1, id2)

        if cosine_score is None:
            raise HTTPException(
                status_code=400,
                detail="Cannot compute similarity — one or both invoices lack embeddings",
            )

        # Run Pass 2
        analysis = analyze_pair_with_retry(inv1, inv2, cosine_score)
        save_result(conn, analysis)

        # Return in the format the UI expects
        return _format_response(analysis, inv1, inv2)


def _get_cached_result(conn, id1: str, id2: str) -> dict | None:
    """Check if we have a cached Pass 2 result."""
    query = """
        SELECT pass1_score, pass2_score, overview, similarities,
               differences, conclusion, recommendation, analyzed_at
        FROM similarity_results
        WHERE (invoice_id_1 = %s AND invoice_id_2 = %s)
           OR (invoice_id_1 = %s AND invoice_id_2 = %s)
        ORDER BY analyzed_at DESC LIMIT 1
    """
    with conn.cursor() as cur:
        cur.execute(query, (id1, id2, id2, id1))
        if cur.rowcount == 0:
            return None
        columns = [desc[0] for desc in cur.description]
        row = dict(zip(columns, cur.fetchone()))

    inv1 = get_invoice(conn, id1)
    inv2 = get_invoice(conn, id2)

    return {
        "similarityScore": float(row["pass2_score"]) if row["pass2_score"] else None,
        "pass1Score": float(row["pass1_score"]) if row["pass1_score"] else None,
        "overview": row["overview"],
        "similarities": (
            row["similarities"] if isinstance(row["similarities"], list)
            else json.loads(row["similarities"] or "[]")
        ),
        "differences": (
            row["differences"] if isinstance(row["differences"], list)
            else json.loads(row["differences"] or "[]")
        ),
        "conclusion": row["conclusion"],
        "recommendation": row["recommendation"],
        "analyzedAt": row["analyzed_at"].isoformat() if row["analyzed_at"] else None,
        "cached": True,
        "inv1": _format_invoice(inv1),
        "inv2": _format_invoice(inv2),
    }


def _compute_cosine(conn, id1: str, id2: str) -> float | None:
    """Compute cosine similarity directly between two invoices."""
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


def _format_invoice(inv: dict) -> dict:
    """Format invoice for the UI response."""
    return {
        "invoiceId": inv["invoice_id"],
        "invoiceNum": inv["invoice_num"],
        "vendor": inv["vendor_normalized"],
        "siteId": inv["site_id"],
        "date": (
            inv["invoice_date"].isoformat()
            if hasattr(inv["invoice_date"], "isoformat")
            else str(inv["invoice_date"])
        ),
        "serviceDate": (
            inv["service_date"].isoformat()
            if inv.get("service_date") and hasattr(inv["service_date"], "isoformat")
            else str(inv.get("service_date", ""))
        ),
        "amount": float(inv["amount"]),
        "status": inv["status"],
        "workOrders": inv.get("work_orders", []),
        "description": inv.get("description_cleaned", ""),
    }


def _format_response(analysis: dict, inv1: dict, inv2: dict) -> dict:
    """Format the full response for the UI."""
    return {
        "similarityScore": analysis.get("similarityScore"),
        "pass1Score": analysis.get("pass1_cosine_score"),
        "overview": analysis.get("overview"),
        "similarities": analysis.get("similarities", []),
        "differences": analysis.get("differences", []),
        "conclusion": analysis.get("conclusion"),
        "recommendation": analysis.get("recommendation"),
        "cached": False,
        "inv1": _format_invoice(inv1),
        "inv2": _format_invoice(inv2),
    }


# --- Vendor Clarification Email Generation ---

class ClarificationRequest(BaseModel):
    invoice_id_1: str
    invoice_id_2: str
    similarity_score: float
    overview: str
    similarities: list[dict]
    differences: list[dict]
    conclusion: str
    inv1: dict
    inv2: dict


CLARIFICATION_PROMPT = """You are a professional accounts payable analyst writing a vendor clarification email.

Given the following AI similarity analysis between two invoices, write a professional, concise email requesting clarification from the vendor. The tone should be firm but courteous — not accusatory.

INVOICE 1:
- Invoice #: {inv1_num}
- Date: {inv1_date}
- Service Date: {inv1_service_date}
- Amount: ${inv1_amount}
- Site: {site_id}
- Description: {inv1_desc}

INVOICE 2:
- Invoice #: {inv2_num}
- Date: {inv2_date}
- Service Date: {inv2_service_date}
- Amount: ${inv2_amount}
- Site: {site_id}
- Description: {inv2_desc}

AI ANALYSIS:
- Similarity Score: {score}%
- Overview: {overview}
- Conclusion: {conclusion}
- Key Similarities: {similarities}
- Key Differences: {differences}

Write the email with:
1. A clear subject line
2. Reference both invoice numbers and amounts
3. Cite the specific similarities the system found (be technical — mention equipment, repairs, materials)
4. Ask 2-3 specific clarifying questions tailored to this situation
5. Set a response deadline of 5 business days
6. Sign off as "Invoice Review Team"

Do NOT use generic placeholder text. Every detail should reference the actual invoice data above."""


@router.post("/generate-clarification")
def generate_clarification(req: ClarificationRequest):
    """Generate a vendor clarification email using Claude based on the analysis data."""
    similarities_text = "; ".join(
        f"{s.get('category', '')}: {s.get('description', '')}" for s in req.similarities
    )
    differences_text = "; ".join(
        f"{d.get('field', '')}: {d.get('invoice1', '')} vs {d.get('invoice2', '')}" for d in req.differences
    )

    prompt = CLARIFICATION_PROMPT.format(
        inv1_num=req.inv1.get("invoiceNum", ""),
        inv1_date=req.inv1.get("date", ""),
        inv1_service_date=req.inv1.get("serviceDate", ""),
        inv1_amount=f"{req.inv1.get('amount', 0):,.2f}",
        inv2_num=req.inv2.get("invoiceNum", ""),
        inv2_date=req.inv2.get("date", ""),
        inv2_service_date=req.inv2.get("serviceDate", ""),
        inv2_amount=f"{req.inv2.get('amount', 0):,.2f}",
        site_id=req.inv1.get("siteId", ""),
        inv1_desc=req.inv1.get("description", ""),
        inv2_desc=req.inv2.get("description", ""),
        score=round(req.similarity_score * 100),
        overview=req.overview,
        conclusion=req.conclusion,
        similarities=similarities_text,
        differences=differences_text,
    )

    bedrock = get_boto3_session().client("bedrock-runtime", region_name=AWS_REGION)

    response = bedrock.converse(
        modelId=LLM_MODEL_ID,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": 1024, "temperature": 0.3},
    )

    output_text = response["output"]["message"]["content"][0]["text"]

    return {"email": output_text, "model": LLM_MODEL_ID}
