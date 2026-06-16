# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Threshold Sweep Evaluation: Recall vs Cost Trade-off

Sweeps the Phase 1 cosine threshold from 0.30 to 0.80 and measures:
- At each threshold: how many true duplicates survive?
- At each threshold: how many total pairs pass to Phase 2 (= cost)?

This helps tune PASS1_THRESHOLD for the customer's specific data.

Requirements: Aurora DB connection (no Bedrock calls)
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from evals.conftest import (
    ensure_results_dir,
    generate_explanation,
    get_db_connection,
    compute_cosine_similarity,
    load_golden_set,
)


SWEEP_THRESHOLDS = [0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80]


def run_threshold_sweep():
    """Sweep cosine thresholds and measure recall at each level."""
    pairs = load_golden_set()
    if not pairs:
        print("ERROR: No labeled pairs found.")
        sys.exit(1)

    conn = get_db_connection()
    print(f"[Threshold Sweep] Connected to Aurora.")
    print(f"[Threshold Sweep] Golden set: {len(pairs)} pairs")
    print(f"[Threshold Sweep] Sweeping: {SWEEP_THRESHOLDS}\n")

    # First, compute cosine scores for all pairs
    scored_pairs = []
    for pair in pairs:
        id1 = pair["invoice_id_1"]
        id2 = pair["invoice_id_2"]
        cosine = compute_cosine_similarity(conn, id1, id2)
        if cosine is not None:
            scored_pairs.append({**pair, "cosine_score": cosine})
        else:
            print(f"  SKIP: {id1} vs {id2} — not in DB")

    conn.close()

    if not scored_pairs:
        print("ERROR: No pairs could be scored. Check DB connectivity.")
        sys.exit(1)

    duplicates = [p for p in scored_pairs if p["label"] == "duplicate"]
    all_pairs = scored_pairs

    print(f"  Scored pairs: {len(scored_pairs)} (duplicates: {len(duplicates)})\n")

    # Sweep
    sweep_results = []

    print(f"{'Threshold':<11} {'Recall':<10} {'Pairs Passing':<15} {'Filter %':<10} {'Risk'}")
    print("-" * 65)

    for threshold in SWEEP_THRESHOLDS:
        # Recall: duplicates that would survive this threshold
        dup_passed = [p for p in duplicates if p["cosine_score"] >= threshold]
        recall = len(dup_passed) / len(duplicates) if duplicates else 0

        # Total pairs passing (proxy for Phase 2 cost)
        all_passed = [p for p in all_pairs if p["cosine_score"] >= threshold]
        filter_ratio = 1 - (len(all_passed) / len(all_pairs)) if all_pairs else 0

        # Risk assessment
        if recall < 1.0:
            missed = [p for p in duplicates if p["cosine_score"] < threshold]
            risk = f"MISSES {len(missed)} dupe(s)!"
        elif filter_ratio < 0.3:
            risk = "Low filter (costly)"
        else:
            risk = "OK"

        sweep_results.append({
            "threshold": threshold,
            "recall": round(recall, 4),
            "pairs_passing": len(all_passed),
            "filter_ratio": round(filter_ratio, 4),
            "duplicates_passing": len(dup_passed),
            "duplicates_total": len(duplicates),
        })

        print(f"{threshold:<11.2f} {recall:<10.1%} {len(all_passed):<15} {filter_ratio:<10.1%} {risk}")

    # Find optimal threshold
    valid = [r for r in sweep_results if r["recall"] == 1.0]
    if valid:
        optimal = max(valid, key=lambda r: r["filter_ratio"])
        print(f"\n--- Recommendation ---")
        print(f"  Optimal threshold: {optimal['threshold']}")
        print(f"  Achieves 100% recall with {optimal['filter_ratio']:.1%} filter ratio")
        print(f"  ({optimal['pairs_passing']} pairs pass to Phase 2)")
    else:
        print(f"\n--- WARNING ---")
        print(f"  No threshold achieves 100% recall on this golden set.")
        print(f"  Lowest duplicate cosine score: {min(p['cosine_score'] for p in duplicates):.4f}")
        print(f"  Set threshold BELOW this value to catch all duplicates.")

    # Score distribution by label
    print(f"\n--- Cosine Score Distribution ---")
    for label in ["duplicate", "legitimate", "ambiguous"]:
        label_pairs = [p for p in scored_pairs if p["label"] == label]
        if label_pairs:
            scores = [p["cosine_score"] for p in label_pairs]
            print(f"  {label:>12}: min={min(scores):.4f}  max={max(scores):.4f}  "
                  f"avg={sum(scores)/len(scores):.4f}  n={len(scores)}")

    # Save results
    results_dir = ensure_results_dir()
    output = {
        "eval": "threshold_sweep",
        "sweep_thresholds": SWEEP_THRESHOLDS,
        "optimal_threshold": optimal["threshold"] if valid else None,
        "sweep_results": sweep_results,
        "score_distribution": {
            label: [p["cosine_score"] for p in scored_pairs if p["label"] == label]
            for label in ["duplicate", "legitimate", "ambiguous"]
        },
    }
    output_path = results_dir / "threshold_sweep.json"
    output_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nResults saved to: {output_path}")

    return output


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Phase 1 Threshold Sweep")
    parser.add_argument("--explain", action="store_true", help="Generate plain-English narrative of results using Claude")
    args = parser.parse_args()

    output = run_threshold_sweep()

    if args.explain:
        print("\n" + "=" * 70)
        print("EXPLANATION (generated by Claude)")
        print("=" * 70 + "\n")
        explanation = generate_explanation(output, "threshold_sweep")
        print(explanation)
