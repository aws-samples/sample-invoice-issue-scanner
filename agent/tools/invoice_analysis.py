# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Invoice analysis tools for the Invoice Review Agent.

Tools in this module handle invoice data retrieval, comparison,
and duplicate detection analysis.
"""

import json

from agent.data_loader import (
    get_flagged_invoices,
    get_invoice,
    get_comparison,
    get_ai_similarity,
    get_historical_invoices,
)


def get_daily_error_report() -> str:
    """Retrieve the daily error report showing all flagged invoices.

    Returns a summary of total flagged invoices broken down by error type,
    plus the full list of flagged invoices with their details.

    Call this when the user asks about today's flagged invoices, the error
    report, or wants an overview of detected issues.
    """
    data = get_flagged_invoices()
    return json.dumps(data)


def get_invoice_detail(invoice_id: str) -> str:
    """Retrieve full details for a single invoice by its ID.

    Args:
        invoice_id: The invoice identifier (e.g., "INV-001")

    Returns the complete enriched invoice record including vendor, site,
    amount, description, line items, keyword matches, and confidence score.

    Call this when the user asks about a specific invoice or wants to drill
    into the details of a flagged item.
    """
    invoice = get_invoice(invoice_id)
    if not invoice:
        return json.dumps({"error": f"Invoice {invoice_id} not found"})
    return json.dumps(invoice)


def compare_invoice_pair(invoice_id_1: str, invoice_id_2: str) -> str:
    """Retrieve a side-by-side comparison of two invoices flagged as potential duplicates.

    Args:
        invoice_id_1: First invoice identifier
        invoice_id_2: Second invoice identifier

    Returns the comparison data including match reason, both invoice records,
    and a field-by-field comparison summary.

    Call this when the user asks to compare two invoices or wants to see why
    a pair was flagged by Rule 2 (Dup Work Order) or Rule 4 (Dup Date+Amount).
    """
    comparison = get_comparison(invoice_id_1, invoice_id_2)
    if not comparison:
        return json.dumps({"error": f"Comparison not found for {invoice_id_1} vs {invoice_id_2}"})
    return json.dumps(comparison)


def get_ai_similarity_analysis(invoice_id_1: str, invoice_id_2: str) -> str:
    """Retrieve AI semantic similarity analysis for a pair of invoices.

    Args:
        invoice_id_1: First invoice identifier
        invoice_id_2: Second invoice identifier

    Returns the AI-generated analysis including similarity score, overview,
    detailed similarities/differences, and a recommendation.

    Call this when the user asks about AI similarity findings (Rule 5) or
    wants to understand why two invoices were flagged as semantically similar.
    Requires compare_invoice_pair to have been called first for context.
    """
    analysis = get_ai_similarity(invoice_id_1, invoice_id_2)
    if not analysis:
        return json.dumps({"error": f"AI analysis not found for {invoice_id_1} vs {invoice_id_2}"})
    return json.dumps(analysis)


def search_historical_invoices(
    vendor: str = "",
    site: str = "",
    invoice_num: str = "",
    work_order: str = "",
) -> str:
    """Search the historical invoice store with optional filters.

    Args:
        vendor: Filter by vendor name (exact match)
        site: Filter by site ID (exact match)
        invoice_num: Filter by invoice number (partial match)
        work_order: Filter by work order number (exact match)

    Returns matching invoices from the 90-day historical window.

    Call this when the user asks to search for invoices, look up a vendor's
    history, or find the original version of a "Revised" invoice (Rule 3).
    """
    results = get_historical_invoices(
        vendor=vendor or None,
        site=site or None,
        invoice_num=invoice_num or None,
        work_order=work_order or None,
    )
    return json.dumps({"results": results, "count": len(results)})
