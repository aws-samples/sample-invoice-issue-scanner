# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Model Comparison Evaluation: LLM-as-Judge Model Selection

Compares different Claude model families (Haiku, Sonnet, Opus) for Phase 2
pairwise invoice analysis. This is the biggest cost lever in the pipeline —
choosing the right model can reduce per-pair cost by 10-50x while maintaining
acceptable accuracy.

Metrics per model:
- Accuracy (precision/recall vs golden set)
- Latency (time per pair)
- Cost (input + output tokens at model pricing)
- Score calibration (do scores land in expected ranges?)

Usage:
    uv run python evals/scripts/eval_model_compare.py
    uv run python evals/scripts/eval_model_compare.py --models haiku,sonnet
    uv run python evals/scripts/eval_model_compare.py --limit 5

Requirements: Aurora DB + Bedrock access to all specified models
"""

import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from evals.conftest import (
    ensure_results_dir,
    generate_explanation,
    get_db_connection,
    get_invoice,
    compute_cosine_similarity,
    load_golden_set,
)
from pipeline.config import AWS_REGION, PASS2_THRESHOLD, get_boto3_session
from pipeline.engine_c.prompts import SYSTEM_PROMPT, build_pass2_prompt

# Model catalog — add new models here as they become available
# ┌─────────────────────────────────────────────────────────────────────────────┐
# │ PRICING: Verify at https://aws.amazon.com/bedrock/pricing/ before each run │
# │ LLM pricing changes frequently. Update the values below to match current   │
# │ rates. Last verified: June 2026.                                           │
# └─────────────────────────────────────────────────────────────────────────────┘
MODEL_CATALOG = {
    "haiku": {
        "model_id": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
        "display_name": "Claude Haiku 4.5",
        "input_cost_per_1m": 1.00,
        "output_cost_per_1m": 5.00,
        "tier": "fast/cheap",
    },
    "sonnet": {
        "model_id": "us.anthropic.claude-sonnet-4-6-20260515-v1:0",
        "display_name": "Claude Sonnet 4.6",
        "input_cost_per_1m": 3.00,
        "output_cost_per_1m": 15.00,
        "tier": "balanced",
    },
    "opus": {
        "model_id": "us.anthropic.claude-opus-4-6-20260515-v1:0",
        "display_name": "Claude Opus 4.6",
        "input_cost_per_1m": 5.00,
        "output_cost_per_1m": 25.00,
        "tier": "highest quality",
    },
}


def analyze_with_model(model_id: str, inv1: dict, inv2: dict, cosine_score: float) -> dict:
    """Run Phase 2 analysis using a specific model."""
    bedrock_client = get_boto3_session().client("bedrock-runtime", region_name=AWS_REGION)
    user_prompt = build_pass2_prompt(inv1, inv2, cosine_score)

    start = time.time()
    response = bedrock_client.converse(
        modelId=model_id,
        messages=[{"role": "user", "content": [{"text": user_prompt}]}],
        system=[{"text": SYSTEM_PROMPT}],
        inferenceConfig={"maxTokens": 2048, "temperature": 0.1},
    )
    latency = time.time() - start

    response_text = response["output"]["message"]["content"][0]["text"]
    usage = response.get("usage", {})

    # Parse JSON response
    cleaned = response_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

    try:
        analysis = json.loads(cleaned)
    except json.JSONDecodeError:
        analysis = {"similarityScore": 0, "recommendation": "PARSE_ERROR", "overview": "Failed to parse"}

    analysis["latency_s"] = round(latency, 2)
    analysis["input_tokens"] = usage.get("inputTokens", 0)
    analysis["output_tokens"] = usage.get("outputTokens", 0)

    return analysis


def run_model_compare(models: list[str] = None, pair_limit: int = None):
    """
    Compare models on the golden set.

    Args:
        models: List of model keys from MODEL_CATALOG (default: all)
        pair_limit: Max pairs to test per model (to control cost)
    """
    models = models or list(MODEL_CATALOG.keys())
    invalid = [m for m in models if m not in MODEL_CATALOG]
    if invalid:
        print(f"ERROR: Unknown models: {invalid}")
        print(f"       Available: {list(MODEL_CATALOG.keys())}")
        sys.exit(1)

    pairs = load_golden_set()
    pairs = [p for p in pairs if p.get("expected_phase1_pass", True)]
    if pair_limit:
        pairs = pairs[:pair_limit]

    if not pairs:
        print("ERROR: No evaluable pairs found.")
        sys.exit(1)

    conn = get_db_connection()
    print(f"[Model Compare] Connected to Aurora.")
    print(f"[Model Compare] Models: {', '.join(models)}")
    print(f"[Model Compare] Pairs: {len(pairs)}")
    print(f"[Model Compare] Total Bedrock calls: {len(pairs) * len(models)}")

    # Estimate cost
    for model_key in models:
        m = MODEL_CATALOG[model_key]
        est_cost = len(pairs) * (m["input_cost_per_1m"] * 0.002 + m["output_cost_per_1m"] * 0.001)
        print(f"  {m['display_name']}: ~${est_cost:.3f} estimated")

    print()

    # Run each model on all pairs
    all_results = {}

    for model_key in models:
        model_info = MODEL_CATALOG[model_key]
        model_id = model_info["model_id"]
        print(f"\n--- {model_info['display_name']} ({model_info['tier']}) ---")

        model_results = []

        for i, pair in enumerate(pairs, 1):
            id1 = pair["invoice_id_1"]
            id2 = pair["invoice_id_2"]

            inv1 = get_invoice(conn, id1)
            inv2 = get_invoice(conn, id2)
            if not inv1 or not inv2:
                print(f"  [{i}/{len(pairs)}] SKIP {id1} vs {id2} — not in DB")
                continue

            cosine = compute_cosine_similarity(conn, id1, id2) or 0.0

            print(f"  [{i}/{len(pairs)}] {id1} vs {id2}...", end=" ", flush=True)

            try:
                analysis = analyze_with_model(model_id, inv1, inv2, cosine)
                ai_score = analysis.get("similarityScore", 0)
                rec = analysis.get("recommendation", "UNKNOWN")
                lat = analysis.get("latency_s", 0)
                print(f"score={ai_score:.3f} rec={rec} ({lat:.1f}s)")

                expected_range = pair.get("expected_phase2_score_range", [0, 1])
                model_results.append({
                    "invoice_id_1": id1,
                    "invoice_id_2": id2,
                    "label": pair["label"],
                    "ai_score": round(ai_score, 4),
                    "recommendation": rec,
                    "expected_recommendation": pair.get("expected_recommendation"),
                    "score_in_range": expected_range[0] <= ai_score <= expected_range[1],
                    "rec_correct": rec == pair.get("expected_recommendation"),
                    "latency_s": lat,
                    "input_tokens": analysis.get("input_tokens", 0),
                    "output_tokens": analysis.get("output_tokens", 0),
                })
            except Exception as e:
                print(f"ERROR: {e}")
                model_results.append({
                    "invoice_id_1": id1,
                    "invoice_id_2": id2,
                    "label": pair["label"],
                    "error": str(e),
                })

            time.sleep(0.3)  # Avoid throttling

        all_results[model_key] = model_results

    conn.close()

    # --- Compute per-model metrics ---
    print("\n\n" + "=" * 90)
    print("MODEL COMPARISON RESULTS")
    print("=" * 90)

    model_metrics = {}

    for model_key in models:
        model_info = MODEL_CATALOG[model_key]
        results = all_results[model_key]
        evaluated = [r for r in results if "error" not in r]

        if not evaluated:
            model_metrics[model_key] = {"error": "no results"}
            continue

        duplicates = [r for r in evaluated if r["label"] == "duplicate"]
        legitimate = [r for r in evaluated if r["label"] == "legitimate"]

        # Recall & precision
        dup_flagged = [r for r in duplicates if r["ai_score"] >= PASS2_THRESHOLD]
        recall = len(dup_flagged) / len(duplicates) if duplicates else 0

        all_flagged = [r for r in evaluated if r["ai_score"] >= PASS2_THRESHOLD]
        true_pos = [r for r in all_flagged if r["label"] == "duplicate"]
        precision = len(true_pos) / len(all_flagged) if all_flagged else 0

        # Calibration & recommendation accuracy
        calibration = sum(1 for r in evaluated if r.get("score_in_range")) / len(evaluated)
        rec_accuracy = sum(1 for r in evaluated if r.get("rec_correct")) / len(evaluated)

        # Latency
        latencies = [r["latency_s"] for r in evaluated]
        avg_latency = statistics.mean(latencies)

        # Cost
        total_input = sum(r.get("input_tokens", 0) for r in evaluated)
        total_output = sum(r.get("output_tokens", 0) for r in evaluated)
        total_cost = (
            (total_input / 1_000_000) * model_info["input_cost_per_1m"]
            + (total_output / 1_000_000) * model_info["output_cost_per_1m"]
        )
        cost_per_pair = total_cost / len(evaluated) if evaluated else 0

        model_metrics[model_key] = {
            "display_name": model_info["display_name"],
            "tier": model_info["tier"],
            "recall": round(recall, 4),
            "precision": round(precision, 4),
            "calibration": round(calibration, 4),
            "rec_accuracy": round(rec_accuracy, 4),
            "avg_latency_s": round(avg_latency, 2),
            "total_cost": round(total_cost, 4),
            "cost_per_pair": round(cost_per_pair, 4),
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "pairs_evaluated": len(evaluated),
        }

    # Print comparison table
    print(f"\n{'Model':<22} {'Recall':<8} {'Prec':<8} {'Calib':<8} {'Rec Acc':<8} "
          f"{'Latency':<9} {'$/pair':<8} {'Tier'}")
    print("-" * 90)

    for model_key in models:
        m = model_metrics.get(model_key, {})
        if "error" in m:
            print(f"  {model_key:<20} ERROR: {m['error']}")
            continue
        print(f"  {m['display_name']:<20} {m['recall']:<8.1%} {m['precision']:<8.1%} "
              f"{m['calibration']:<8.1%} {m['rec_accuracy']:<8.1%} "
              f"{m['avg_latency_s']:<9.1f} ${m['cost_per_pair']:<7.4f} {m['tier']}")

    # Cost multiplier comparison
    if len([m for m in model_metrics.values() if "error" not in m]) > 1:
        cheapest = min(
            (m for m in model_metrics.values() if "error" not in m and m["cost_per_pair"] > 0),
            key=lambda x: x["cost_per_pair"]
        )
        print(f"\n--- Cost Comparison (relative to {cheapest['display_name']}) ---")
        for model_key in models:
            m = model_metrics.get(model_key, {})
            if "error" in m or m.get("cost_per_pair", 0) == 0:
                continue
            multiplier = m["cost_per_pair"] / cheapest["cost_per_pair"]
            print(f"  {m['display_name']:<20} {multiplier:.1f}x  (${m['cost_per_pair']:.4f}/pair)")

    # Recommendation
    print(f"\n--- Recommendation ---")
    viable = {k: v for k, v in model_metrics.items() if "error" not in v and v["recall"] >= 0.95}
    if viable:
        best_value = min(viable.items(), key=lambda x: x[1]["cost_per_pair"])
        print(f"  Best value (recall >= 95%): {best_value[1]['display_name']}")
        print(f"    Recall={best_value[1]['recall']:.1%}, Cost=${best_value[1]['cost_per_pair']:.4f}/pair")

        best_quality = max(viable.items(), key=lambda x: x[1]["recall"] + x[1]["precision"])
        if best_quality[0] != best_value[0]:
            print(f"  Best quality: {best_quality[1]['display_name']}")
            print(f"    Recall={best_quality[1]['recall']:.1%}, Precision={best_quality[1]['precision']:.1%}")
    else:
        print("  WARNING: No model achieves >= 95% recall. Review golden set or prompt tuning.")

    # Save results
    results_dir = ensure_results_dir()
    output = {
        "eval": "model_compare",
        "models_tested": models,
        "pass2_threshold": PASS2_THRESHOLD,
        "metrics": model_metrics,
        "detailed_results": all_results,
    }
    output_path = results_dir / "model_compare.json"
    output_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nResults saved to: {output_path}")

    return output


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Model Comparison Evaluation")
    parser.add_argument("--models", type=str, default=None,
                        help="Comma-separated model keys (haiku,sonnet,opus)")
    parser.add_argument("--limit", type=int, default=None, help="Max pairs per model")
    parser.add_argument("--explain", action="store_true", help="Generate plain-English narrative of results using Claude")
    args = parser.parse_args()

    model_list = args.models.split(",") if args.models else None
    output = run_model_compare(models=model_list, pair_limit=args.limit)

    if args.explain and output:
        print("\n" + "=" * 70)
        print("EXPLANATION (generated by Claude)")
        print("=" * 70 + "\n")
        explanation = generate_explanation(output, "model_compare")
        print(explanation)
