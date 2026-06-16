# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
End-to-End Pipeline Evaluation

Runs the complete two-phase pipeline on golden set pairs and measures
the full-funnel accuracy: ingestion -> Phase 1 filter -> Phase 2 judge -> recommendation.

Metrics:
- Precision at FLAG_FOR_REVIEW: Of all pairs flagged, % that are true duplicates
- Recall at FLAG_FOR_REVIEW: Of true duplicates, % that get flagged
- Latency: Time per pair through the full pipeline
- Cost efficiency: Phase 2 calls saved by Phase 1 filtering

Requirements: Aurora DB + Bedrock access
"""

import json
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
from pipeline.config import PASS1_THRESHOLD, PASS2_THRESHOLD
from pipeline.engine_c.pass2_analysis import analyze_pair_with_retry


def run_e2e_eval():
    """Run the complete pipeline on golden set and measure end-to-end accuracy."""
    pairs = load_golden_set()
    if not pairs:
        print("ERROR: No labeled pairs found.")
        sys.exit(1)

    conn = get_db_connection()
    print(f"[E2E Eval] Connected to Aurora.")
    print(f"[E2E Eval] Phase 1 threshold: {PASS1_THRESHOLD}")
    print(f"[E2E Eval] Phase 2 threshold: {PASS2_THRESHOLD}")
    print(f"[E2E Eval] Golden set: {len(pairs)} pairs\n")

    results = []
    total_phase2_calls = 0
    total_latency = 0

    for i, pair in enumerate(pairs, 1):
        id1 = pair["invoice_id_1"]
        id2 = pair["invoice_id_2"]
        label = pair["label"]

        inv1 = get_invoice(conn, id1)
        inv2 = get_invoice(conn, id2)
        if not inv1 or not inv2:
            print(f"  [{i}/{len(pairs)}] SKIP {id1} vs {id2} — not in DB")
            results.append({
                **pair, "phase1_pass": None, "ai_score": None,
                "final_recommendation": None, "error": "missing_invoice"
            })
            continue

        start_time = time.time()

        # Phase 1: Cosine similarity check
        cosine = compute_cosine_similarity(conn, id1, id2)
        if cosine is None:
            print(f"  [{i}/{len(pairs)}] SKIP {id1} vs {id2} — no embeddings")
            results.append({
                **pair, "phase1_pass": None, "ai_score": None,
                "final_recommendation": None, "error": "no_embedding"
            })
            continue

        phase1_pass = cosine >= PASS1_THRESHOLD

        if not phase1_pass:
            # Filtered out at Phase 1 — no Claude call
            elapsed = time.time() - start_time
            print(f"  [{i}/{len(pairs)}] {id1} vs {id2}: "
                  f"cosine={cosine:.3f} < {PASS1_THRESHOLD} -> FILTERED ({elapsed:.1f}s)")
            results.append({
                **pair,
                "cosine_score": round(cosine, 4),
                "phase1_pass": False,
                "ai_score": None,
                "final_recommendation": "FILTERED_PHASE1",
                "latency_s": round(elapsed, 2),
            })
            total_latency += elapsed
            continue

        # Phase 2: Claude analysis
        print(f"  [{i}/{len(pairs)}] {id1} vs {id2}: cosine={cosine:.3f} -> Phase 2...", end=" ", flush=True)
        analysis = analyze_pair_with_retry(inv1, inv2, cosine)
        total_phase2_calls += 1

        ai_score = analysis.get("similarityScore", 0)
        recommendation = analysis.get("recommendation", "UNKNOWN")
        flagged = ai_score >= PASS2_THRESHOLD

        elapsed = time.time() - start_time
        total_latency += elapsed

        print(f"score={ai_score:.3f} rec={recommendation} ({elapsed:.1f}s)")

        results.append({
            **pair,
            "cosine_score": round(cosine, 4),
            "phase1_pass": True,
            "ai_score": round(ai_score, 4),
            "final_recommendation": recommendation,
            "flagged": flagged,
            "latency_s": round(elapsed, 2),
        })

    conn.close()

    # --- Compute end-to-end metrics ---
    evaluated = [r for r in results if r.get("error") is None]
    duplicates = [r for r in evaluated if r["label"] == "duplicate"]
    legitimate = [r for r in evaluated if r["label"] == "legitimate"]

    # A pair is "caught" if it reaches Phase 2 AND gets flagged
    caught_dupes = [r for r in duplicates if r.get("flagged")]
    # A pair is "missed" if it either fails Phase 1 OR gets dismissed in Phase 2
    missed_dupes = [r for r in duplicates if not r.get("flagged")]

    e2e_recall = len(caught_dupes) / len(duplicates) if duplicates else 0

    # Precision: of all flagged pairs, how many are true duplicates?
    all_flagged = [r for r in evaluated if r.get("flagged")]
    true_pos = [r for r in all_flagged if r["label"] == "duplicate"]
    e2e_precision = len(true_pos) / len(all_flagged) if all_flagged else 0

    # Cost savings from Phase 1
    phase1_filtered = [r for r in evaluated if not r.get("phase1_pass")]
    savings_ratio = len(phase1_filtered) / len(evaluated) if evaluated else 0

    # Latency stats
    latencies = [r["latency_s"] for r in evaluated if "latency_s" in r]
    avg_latency = sum(latencies) / len(latencies) if latencies else 0

    # --- Print results ---
    print("\n" + "=" * 85)
    print("END-TO-END PIPELINE RESULTS")
    print("=" * 85)

    print(f"\n{'Pair':<28} {'Label':<11} {'Cos':<6} {'P1':<4} {'AI':<6} {'Recommendation':<20} {'Time'}")
    print("-" * 85)
    for r in evaluated:
        id_pair = f"{r['invoice_id_1']} vs {r['invoice_id_2']}"
        if len(id_pair) > 26:
            id_pair = id_pair[:26] + ".."
        cos = f"{r.get('cosine_score', 0):.3f}" if r.get("cosine_score") else "N/A"
        p1 = "YES" if r.get("phase1_pass") else "NO"
        ai = f"{r['ai_score']:.3f}" if r.get("ai_score") is not None else "-"
        rec = r.get("final_recommendation", "N/A")
        lat = f"{r.get('latency_s', 0):.1f}s"
        print(f"{id_pair:<28} {r['label']:<11} {cos:<6} {p1:<4} {ai:<6} {rec:<20} {lat}")

    print(f"\n--- Pipeline Summary ---")
    print(f"  Total pairs:            {len(evaluated)}")
    print(f"  Filtered at Phase 1:    {len(phase1_filtered)} ({savings_ratio:.0%} cost savings)")
    print(f"  Sent to Phase 2:        {total_phase2_calls}")
    print(f"  Flagged for review:     {len(all_flagged)}")

    print(f"\n--- Key Metrics ---")
    print(f"  E2E RECALL:             {e2e_recall:.1%}  (target: >95%)")
    print(f"  E2E PRECISION:          {e2e_precision:.1%}  (target: >85%)")
    print(f"  Cost savings (P1):      {savings_ratio:.1%} of pairs never hit Bedrock")
    print(f"  Avg latency:            {avg_latency:.1f}s per pair")

    if missed_dupes:
        print(f"\n--- CRITICAL: Missed Duplicates ---")
        for r in missed_dupes:
            stage = "Phase 1" if not r.get("phase1_pass") else "Phase 2"
            print(f"  {r['invoice_id_1']} vs {r['invoice_id_2']}: lost at {stage}")
            print(f"    cosine={r.get('cosine_score')}, ai_score={r.get('ai_score')}")
            print(f"    Reason: {r.get('reason', 'N/A')}")

    # Save results
    results_dir = ensure_results_dir()
    output = {
        "eval": "end_to_end",
        "thresholds": {"pass1": PASS1_THRESHOLD, "pass2": PASS2_THRESHOLD},
        "metrics": {
            "e2e_recall": round(e2e_recall, 4),
            "e2e_precision": round(e2e_precision, 4),
            "cost_savings_ratio": round(savings_ratio, 4),
            "avg_latency_s": round(avg_latency, 2),
            "phase2_calls": total_phase2_calls,
            "total_pairs": len(evaluated),
            "flagged_count": len(all_flagged),
            "missed_duplicates": len(missed_dupes),
        },
        "results": results,
    }
    output_path = results_dir / "end_to_end.json"
    output_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nResults saved to: {output_path}")

    return output


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="End-to-End Pipeline Evaluation")
    parser.add_argument("--explain", action="store_true", help="Generate plain-English narrative of results using Claude")
    args = parser.parse_args()

    output = run_e2e_eval()

    if args.explain and output:
        print("\n" + "=" * 70)
        print("EXPLANATION (generated by Claude)")
        print("=" * 70 + "\n")
        explanation = generate_explanation(output, "end_to_end")
        print(explanation)
