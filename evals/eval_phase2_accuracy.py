# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Phase 2 Evaluation: Claude LLM Judge Accuracy

Measures whether Claude's pairwise analysis correctly distinguishes
duplicates from legitimate invoices.

Metrics:
- Precision: Of pairs Claude flags, how many are true duplicates?
- Recall: Of true duplicates, how many does Claude flag?
- Score calibration: Do AI scores land in expected ranges?
- Recommendation accuracy: Does the recommendation match ground truth?

Requirements: Aurora DB + Bedrock access (~$0.02 per pair)
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from evals.conftest import (
    ensure_results_dir,
    get_db_connection,
    get_invoice,
    compute_cosine_similarity,
    load_golden_set,
)
from pipeline.config import PASS2_THRESHOLD
from pipeline.engine_c.pass2_analysis import analyze_pair_with_retry


def run_phase2_eval(use_cached: bool = False):
    """
    Evaluate Phase 2 accuracy against the golden set.

    Args:
        use_cached: If True, use cached results from similarity_results table
                    instead of making live Bedrock calls.
    """
    pairs = load_golden_set()
    # Only evaluate pairs expected to pass Phase 1 (Phase 2 never sees the rest)
    pairs = [p for p in pairs if p.get("expected_phase1_pass", True)]

    if not pairs:
        print("ERROR: No evaluable pairs found.")
        sys.exit(1)

    conn = get_db_connection()
    print(f"[Phase 2 Eval] Connected to Aurora.")
    print(f"[Phase 2 Eval] Threshold: {PASS2_THRESHOLD}")
    print(f"[Phase 2 Eval] Pairs to evaluate: {len(pairs)}")
    print(f"[Phase 2 Eval] Mode: {'cached' if use_cached else 'live (Bedrock calls)'}\n")

    results = []

    for i, pair in enumerate(pairs, 1):
        id1 = pair["invoice_id_1"]
        id2 = pair["invoice_id_2"]
        label = pair["label"]

        inv1 = get_invoice(conn, id1)
        inv2 = get_invoice(conn, id2)

        if not inv1 or not inv2:
            print(f"  [{i}/{len(pairs)}] SKIP {id1} vs {id2} — invoice not in DB")
            results.append({**pair, "ai_score": None, "recommendation": None, "error": "missing_invoice"})
            continue

        cosine = compute_cosine_similarity(conn, id1, id2)

        if use_cached:
            analysis = _get_cached_result(conn, id1, id2)
            if not analysis:
                print(f"  [{i}/{len(pairs)}] SKIP {id1} vs {id2} — no cached result")
                results.append({**pair, "ai_score": None, "recommendation": None, "error": "no_cache"})
                continue
        else:
            print(f"  [{i}/{len(pairs)}] Analyzing {id1} vs {id2} (cosine={cosine:.3f})...", end=" ", flush=True)
            analysis = analyze_pair_with_retry(inv1, inv2, cosine or 0.0)
            print(f"score={analysis.get('similarityScore', 'ERR')}")

        ai_score = analysis.get("similarityScore", 0)
        recommendation = analysis.get("recommendation", "UNKNOWN")
        expected_range = pair.get("expected_phase2_score_range", [0, 1])

        score_in_range = expected_range[0] <= ai_score <= expected_range[1]
        rec_matches = recommendation == pair.get("expected_recommendation", "")

        results.append({
            **pair,
            "ai_score": round(ai_score, 4),
            "recommendation": recommendation,
            "cosine_score": round(cosine, 4) if cosine else None,
            "score_in_expected_range": score_in_range,
            "recommendation_matches": rec_matches,
            "overview": analysis.get("overview", ""),
            "similarities_count": len(analysis.get("similarities", [])),
            "differences_count": len(analysis.get("differences", [])),
        })

    conn.close()

    # --- Compute metrics ---
    evaluated = [r for r in results if r.get("ai_score") is not None]
    duplicates = [r for r in evaluated if r["label"] == "duplicate"]
    legitimate = [r for r in evaluated if r["label"] == "legitimate"]

    # Recall: of true duplicates, how many does Claude flag (score >= threshold)?
    dup_flagged = [r for r in duplicates if r["ai_score"] >= PASS2_THRESHOLD]
    recall = len(dup_flagged) / len(duplicates) if duplicates else 0

    # Precision: of all pairs flagged, how many are true duplicates?
    all_flagged = [r for r in evaluated if r["ai_score"] >= PASS2_THRESHOLD]
    true_pos_in_flagged = [r for r in all_flagged if r["label"] == "duplicate"]
    precision = len(true_pos_in_flagged) / len(all_flagged) if all_flagged else 0

    # Score calibration
    scores_in_range = [r for r in evaluated if r.get("score_in_expected_range")]
    calibration = len(scores_in_range) / len(evaluated) if evaluated else 0

    # Recommendation accuracy
    rec_correct = [r for r in evaluated if r.get("recommendation_matches")]
    rec_accuracy = len(rec_correct) / len(evaluated) if evaluated else 0

    # --- Print results ---
    print("\n" + "=" * 80)
    print("PHASE 2 ACCURACY RESULTS")
    print("=" * 80)

    print(f"\n{'Pair':<30} {'Label':<11} {'AI Score':<9} {'Rec':<20} {'Range OK':<9} {'Rec OK':<7}")
    print("-" * 80)
    for r in evaluated:
        id_pair = f"{r['invoice_id_1']} vs {r['invoice_id_2']}"
        if len(id_pair) > 28:
            id_pair = id_pair[:28] + ".."
        range_ok = "YES" if r.get("score_in_expected_range") else "NO"
        rec_ok = "YES" if r.get("recommendation_matches") else "NO"
        print(f"{id_pair:<30} {r['label']:<11} {r['ai_score']:<9.4f} {r['recommendation']:<20} {range_ok:<9} {rec_ok:<7}")

    print(f"\n--- Summary ---")
    print(f"  Total evaluated:        {len(evaluated)}")
    print(f"  Duplicates:             {len(duplicates)} ({len(dup_flagged)} flagged)")
    print(f"  Legitimate:             {len(legitimate)}")
    print(f"\n--- Key Metrics ---")
    print(f"  RECALL:                 {recall:.1%}  (target: >95%)")
    print(f"  PRECISION:              {precision:.1%}  (target: >85%)")
    print(f"  Score calibration:      {calibration:.1%}  (scores in expected range)")
    print(f"  Recommendation match:   {rec_accuracy:.1%}")
    print(f"  Threshold used:         {PASS2_THRESHOLD}")

    # Flag concerning results
    missed_dupes = [r for r in duplicates if r["ai_score"] < PASS2_THRESHOLD]
    if missed_dupes:
        print(f"\n--- WARNING: Missed Duplicates (score < {PASS2_THRESHOLD}) ---")
        for r in missed_dupes:
            print(f"  {r['invoice_id_1']} vs {r['invoice_id_2']}: score={r['ai_score']}")
            print(f"    Reason: {r.get('reason', 'N/A')}")

    false_flags = [r for r in legitimate if r["ai_score"] >= PASS2_THRESHOLD]
    if false_flags:
        print(f"\n--- WARNING: False Positives (legitimate pairs flagged) ---")
        for r in false_flags:
            print(f"  {r['invoice_id_1']} vs {r['invoice_id_2']}: score={r['ai_score']}")
            print(f"    Reason should be legitimate: {r.get('reason', 'N/A')}")

    # Save results
    results_dir = ensure_results_dir()
    output = {
        "eval": "phase2_accuracy",
        "threshold": PASS2_THRESHOLD,
        "metrics": {
            "recall": round(recall, 4),
            "precision": round(precision, 4),
            "calibration": round(calibration, 4),
            "recommendation_accuracy": round(rec_accuracy, 4),
            "total_evaluated": len(evaluated),
            "duplicates_flagged": len(dup_flagged),
            "false_positives": len(false_flags),
        },
        "results": results,
    }
    output_path = results_dir / "phase2_accuracy.json"
    output_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nResults saved to: {output_path}")

    return output


def _get_cached_result(conn, id1: str, id2: str) -> dict | None:
    """Fetch cached Phase 2 result from similarity_results table."""
    query = """
        SELECT pass2_score, overview, similarities, differences, conclusion, recommendation
        FROM similarity_results
        WHERE (invoice_id_1 = %s AND invoice_id_2 = %s)
           OR (invoice_id_1 = %s AND invoice_id_2 = %s)
        ORDER BY analyzed_at DESC LIMIT 1
    """
    with conn.cursor() as cur:
        cur.execute(query, (id1, id2, id2, id1))
        row = cur.fetchone()
        if not row:
            return None
        return {
            "similarityScore": float(row[0]) if row[0] else 0,
            "overview": row[1],
            "similarities": row[2] if isinstance(row[2], list) else json.loads(row[2] or "[]"),
            "differences": row[3] if isinstance(row[3], list) else json.loads(row[3] or "[]"),
            "conclusion": row[4],
            "recommendation": row[5],
        }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Phase 2 Accuracy Evaluation")
    parser.add_argument("--cached", action="store_true", help="Use cached results (no Bedrock calls)")
    args = parser.parse_args()

    run_phase2_eval(use_cached=args.cached)
