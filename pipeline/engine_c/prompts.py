# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Prompt templates for Pass 2 — Claude structured similarity analysis.
"""

SYSTEM_PROMPT = """You are an invoice similarity analyst for a facilities management company.
You compare pairs of vendor invoices to determine if they describe the same work — indicating
potential duplicate billing.

Your analysis must be precise, structured, and actionable. The invoice approver will use your
output to decide whether to flag, investigate, or dismiss the pair.

Always respond with valid JSON matching the schema provided."""

USER_PROMPT_TEMPLATE = """Compare these two invoices and determine if they describe the same or
substantially similar work, which could indicate duplicate billing.

## Invoice 1
- Invoice ID: {inv1_id}
- Invoice #: {inv1_num}
- Vendor: {inv1_vendor}
- Site: {inv1_site}
- Service Date: {inv1_service_date}
- Invoice Date: {inv1_invoice_date}
- Amount: ${inv1_amount:.2f}
- Work Order: {inv1_work_order}
- GL Codes: {inv1_gl_codes}
- Description:
{inv1_description}

## Invoice 2
- Invoice ID: {inv2_id}
- Invoice #: {inv2_num}
- Vendor: {inv2_vendor}
- Site: {inv2_site}
- Service Date: {inv2_service_date}
- Invoice Date: {inv2_invoice_date}
- Amount: ${inv2_amount:.2f}
- Work Order: {inv2_work_order}
- GL Codes: {inv2_gl_codes}
- Description:
{inv2_description}

## Pre-computed Embedding Similarity
Cosine similarity score: {cosine_score:.3f}

## Instructions
Analyze these invoices and return a JSON object with this exact structure:
{{
  "similarityScore": <float 0.0 to 1.0 — your overall assessment>,
  "overview": "<1-2 sentence summary of the relationship between these invoices>",
  "similarities": [
    {{
      "category": "<Complaint|Finding|Fix Applied|Materials|Result|Location|Equipment>",
      "description": "<what is similar>"
    }}
  ],
  "differences": [
    {{
      "field": "<what differs>",
      "invoice1": "<value in invoice 1>",
      "invoice2": "<value in invoice 2>"
    }}
  ],
  "conclusion": "<2-3 sentence recommendation for the approver>",
  "recommendation": "<FLAG_FOR_REVIEW|DISMISS|NEEDS_CLARIFICATION>"
}}

Scoring guidance:
- 0.95-1.00: Near-identical work, almost certainly duplicate billing
- 0.85-0.94: Same core work with minor differences, likely duplicate
- 0.70-0.84: Related work but meaningful differences exist, may be legitimate
- Below 0.70: Different work, dismiss

Return ONLY the JSON object, no other text."""


def build_pass2_prompt(inv1: dict, inv2: dict, cosine_score: float) -> str:
    """Build the user prompt for Pass 2 analysis."""
    return USER_PROMPT_TEMPLATE.format(
        inv1_id=inv1.get("invoice_id", ""),
        inv1_num=inv1.get("invoice_num", ""),
        inv1_vendor=inv1.get("vendor_normalized", ""),
        inv1_site=inv1.get("site_id", ""),
        inv1_service_date=inv1.get("service_date", "N/A"),
        inv1_invoice_date=inv1.get("invoice_date", "N/A"),
        inv1_amount=float(inv1.get("amount", 0)),
        inv1_work_order=", ".join(inv1.get("work_orders", [])) or "N/A",
        inv1_gl_codes=", ".join(inv1.get("gl_codes_distinct", [])),
        inv1_description=inv1.get("description_cleaned", "No description available"),
        inv2_id=inv2.get("invoice_id", ""),
        inv2_num=inv2.get("invoice_num", ""),
        inv2_vendor=inv2.get("vendor_normalized", ""),
        inv2_site=inv2.get("site_id", ""),
        inv2_service_date=inv2.get("service_date", "N/A"),
        inv2_invoice_date=inv2.get("invoice_date", "N/A"),
        inv2_amount=float(inv2.get("amount", 0)),
        inv2_work_order=", ".join(inv2.get("work_orders", [])) or "N/A",
        inv2_gl_codes=", ".join(inv2.get("gl_codes_distinct", [])),
        inv2_description=inv2.get("description_cleaned", "No description available"),
        cosine_score=cosine_score,
    )
