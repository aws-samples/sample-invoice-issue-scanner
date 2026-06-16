# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Phase 1 Evaluation: Embedding Cosine Similarity Recall

Measures whether the Pass 1 pre-filter catches ALL true duplicates.
A missed duplicate at this stage is unrecoverable — it never reaches Claude.

Metrics:
- Recall: % of true duplicates surviving the cosine threshold
- Filter ratio: % of total pairs eliminated (cost savings)
- Score distribution: cosine scores for each label category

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
from pipeline.config import PASS1_THRESHOLD


def run_phase1_eval():
    """Evaluate Phase 1 recall against the golden set."""
    pairs = load_golden_set()
    if not pairs:
        print("ERROR: No labeled pairs found (excluding placeholders).")
        print("       Add your real invoice pairs to evals/golden_set/labeled_pairs.json")
        sys.exit(1)

    conn = get_db_connection()
    print(f"[Phase 1 Eval] Connected to Aurora.")
    print(f"[Phase 1 Eval] Threshold: {PASS1_THRESHOLD}")
    print(f"[Phase 1 Eval] Golden set: {len(pairs)} pairs\n")

    results = []
    missing_invoices = []

    for pair in pairs:
        id1 = pair["invoice_id_1"]
        id2 = pair["invoice_id_2"]
        label = pair["label"]

        cosine = compute_cosine_similarity(conn, id1, id2)
        if cosine is None:
            missing_invoices.append((id1, id2))
            results.append({**pair, "cosine_score": None, "phase1_pass": None})
            continue

        passes_threshold = cosine >= PASS1_THRESHOLD
        results.append({
            **pair,
            "cosine_score": round(cosine, 4),
            "phase1_pass": passes_threshold,
        })

    conn.close()

    # --- Compute metrics ---
    evaluated = [r for r in results if r["cosine_score"] is not None]
    duplicates = [r for r in evaluated if r["label"] == "duplicate"]
    legitimate = [r for r in evaluated if r["label"] == "legitimate"]
    ambiguous = [r for r in evaluated if r["label"] == "ambiguous"]

    # Recall: of true duplicates, how many pass Phase 1?
    dup_passed = [r for r in duplicates if r["phase1_pass"]]
    recall = len(dup_passed) / len(duplicates) if duplicates else 0

    # Filter ratio: of all evaluated pairs, how many get filtered OUT?
    all_passed = [r for r in evaluated if r["phase1_pass"]]
    filter_ratio = 1 - (len(all_passed) / len(evaluated)) if evaluated else 0

    # --- Print results ---
    print("=" * 70)
    print("PHASE 1 RECALL RESULTS")
    print("=" * 70)

    print(f"\n{'Pair':<35} {'Label':<12} {'Cosine':<8} {'Pass?':<6} {'Expected?':<9}")
    print("-" * 70)
    for r in results:
        id_pair = f"{r['invoice_id_1']} vs {r['invoice_id_2']}"
        if len(id_pair) > 33:
            id_pair = id_pair[:33] + ".."
        cosine_str = f"{r['cosine_score']:.4f}" if r["cosine_score"] is not None else "N/A"
        pass_str = "YES" if r["phase1_pass"] else "NO" if r["phase1_pass"] is not None else "N/A"
        expected = "YES" if r.get("expected_phase1_pass") else "NO"
        match = "OK" if r["phase1_pass"] == r.get("expected_phase1_pass") else "MISMATCH"
        print(f"{id_pair:<35} {r['label']:<12} {cosine_str:<8} {pass_str:<6} {expected:<9} {match}")

    print(f"\n--- Summary ---")
    print(f"  Total pairs evaluated:  {len(evaluated)}")
    print(f"  Missing from DB:        {len(missing_invoices)}")
    print(f"  Duplicates:             {len(duplicates)} ({len(dup_passed)} passed Phase 1)")
    print(f"  Legitimate:             {len(legitimate)}")
    print(f"  Ambiguous:              {len(ambiguous)}")
    print(f"\n--- Key Metrics ---")
    print(f"  RECALL (duplicates):    {recall:.1%}  {'PASS' if recall == 1.0 else 'FAIL — duplicates missed!'}")
    print(f"  FILTER RATIO:           {filter_ratio:.1%}  (pairs eliminated before Phase 2)")
    print(f"  Threshold used:         {PASS1_THRESHOLD}")

    if missing_invoices:
        print(f"\n--- Missing Invoices (not in DB) ---")
        for id1, id2 in missing_invoices:
            print(f"  {id1}, {id2}")

    # Failures: duplicates that didn't pass
    missed = [r for r in duplicates if not r["phase1_pass"]]
    if missed:
        print(f"\n--- CRITICAL: Missed Duplicates ---")
        for r in missed:
            print(f"  {r['invoice_id_1']} vs {r['invoice_id_2']}: cosine={r['cosine_score']}")
            print(f"    Reason: {r.get('reason', 'N/A')}")
            print(f"    Action: Lower PASS1_THRESHOLD below {r['cosine_score']} or investigate embeddings")

    # Save results
    results_dir = ensure_results_dir()
    output = {
        "eval": "phase1_recall",
        "threshold": PASS1_THRESHOLD,
        "metrics": {
            "recall": round(recall, 4),
            "filter_ratio": round(filter_ratio, 4),
            "total_evaluated": len(evaluated),
            "duplicates_total": len(duplicates),
            "duplicates_passed": len(dup_passed),
            "duplicates_missed": len(missed),
        },
        "results": results,
    }
    output_path = results_dir / "phase1_recall.json"
    output_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nResults saved to: {output_path}")

    return output


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Phase 1 Recall Evaluation")
    parser.add_argument("--explain", action="store_true", help="Generate plain-English narrative of results using Claude")
    args = parser.parse_args()

    output = run_phase1_eval()

    if args.explain:
        print("\n" + "=" * 70)
        print("EXPLANATION (generated by Claude)")
        print("=" * 70 + "\n")
        explanation = generate_explanation(output, "phase1_recall")
        print(explanation)
