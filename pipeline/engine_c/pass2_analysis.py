# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Pass 2: Full LLM analysis via Amazon Bedrock (Claude) Converse API.

Takes a pair of invoices that passed the Pass 1 threshold and produces
structured similarity analysis with explanation.
"""

import json

import boto3

from pipeline.config import AWS_REGION, LLM_MODEL_ID, get_boto3_session
from pipeline.engine_c.prompts import SYSTEM_PROMPT, build_pass2_prompt


def analyze_pair(inv1: dict, inv2: dict, cosine_score: float) -> dict:
    """
    Run Claude Pass 2 analysis on an invoice pair.

    Returns structured analysis dict with:
    - similarityScore, overview, similarities, differences, conclusion, recommendation
    """
    bedrock_client = get_boto3_session().client("bedrock-runtime", region_name=AWS_REGION)

    user_prompt = build_pass2_prompt(inv1, inv2, cosine_score)

    response = bedrock_client.converse(
        modelId=LLM_MODEL_ID,
        messages=[
            {
                "role": "user",
                "content": [{"text": user_prompt}],
            }
        ],
        system=[{"text": SYSTEM_PROMPT}],
        inferenceConfig={
            "maxTokens": 2048,
            "temperature": 0.1,
        },
    )

    response_text = response["output"]["message"]["content"][0]["text"]

    # Parse JSON response — handle potential markdown code fences
    cleaned = response_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

    analysis = json.loads(cleaned)

    # Attach metadata
    analysis["model_id"] = LLM_MODEL_ID
    analysis["pass1_cosine_score"] = cosine_score
    analysis["invoice_id_1"] = inv1.get("invoice_id")
    analysis["invoice_id_2"] = inv2.get("invoice_id")

    return analysis


def analyze_pair_with_retry(inv1: dict, inv2: dict, cosine_score: float, max_retries: int = 2) -> dict:
    """Analyze with retry on transient failures."""
    import time

    for attempt in range(max_retries + 1):
        try:
            return analyze_pair(inv1, inv2, cosine_score)
        except json.JSONDecodeError as e:
            if attempt < max_retries:
                time.sleep(1)
                continue
            return {
                "error": f"Failed to parse LLM response: {e}",
                "similarityScore": cosine_score,
                "overview": "Analysis failed — LLM response was not valid JSON",
                "similarities": [],
                "differences": [],
                "conclusion": "Manual review required.",
                "recommendation": "NEEDS_CLARIFICATION",
                "invoice_id_1": inv1.get("invoice_id"),
                "invoice_id_2": inv2.get("invoice_id"),
            }
        except Exception as e:
            if "ThrottlingException" in str(e) and attempt < max_retries:
                time.sleep(3 * (attempt + 1))
                continue
            raise
