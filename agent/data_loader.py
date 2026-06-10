# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Shared data access layer for invoice data."""

import json
import os
from pathlib import Path
from typing import Any

# Data directory: prototype/data/ relative to project root
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = _PROJECT_ROOT / "prototype" / "data"


def load_json(filename: str) -> Any:
    """Load a JSON file from the data directory."""
    filepath = DATA_DIR / filename
    if not filepath.exists():
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def get_flagged_invoices() -> dict:
    """Return all flagged invoices with summary."""
    return load_json("flagged-invoices.json") or {"summary": {}, "invoices": []}


def get_invoice(invoice_id: str) -> dict | None:
    """Return a single invoice by ID."""
    data = load_json("invoices.json")
    if not data:
        return None
    for inv in data:
        if inv["id"] == invoice_id:
            return inv
    return None


def get_comparison(id1: str, id2: str) -> dict | None:
    """Return a comparison pair by invoice IDs."""
    data = load_json("comparisons.json")
    if not data:
        return None
    key = f"{id1}|{id2}"
    return data.get(key)


def get_ai_similarity(id1: str, id2: str) -> dict | None:
    """Return AI similarity analysis for an invoice pair."""
    data = load_json("ai-similarity.json")
    if not data:
        return None
    key = f"{id1}|{id2}"
    return data.get(key)


def get_historical_invoices(
    vendor: str | None = None,
    site: str | None = None,
    invoice_num: str | None = None,
    work_order: str | None = None,
) -> list[dict]:
    """Search historical invoices with optional filters."""
    data = load_json("historical-invoices.json")
    if not data:
        return []
    results = data
    if vendor:
        results = [inv for inv in results if inv.get("vendor") == vendor]
    if site:
        results = [inv for inv in results if inv.get("siteId") == site]
    if invoice_num:
        results = [inv for inv in results if invoice_num in str(inv.get("invoiceNum", ""))]
    if work_order:
        results = [inv for inv in results if inv.get("workOrder") == work_order]
    return results


def get_pipeline_summary() -> dict:
    """Return pipeline run summary."""
    return load_json("pipeline-summary.json") or {"summary": {}, "runHistory": []}


def get_review_queue() -> dict:
    """Return manual review queue items."""
    return load_json("review-queue.json") or {"items": []}


def get_exception(exception_id: str) -> dict | None:
    """Return a single exception by ID."""
    data = load_json("exceptions.json")
    if not data:
        return None
    return data.get(exception_id)
