# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Consistency Evaluation: Phase 2 Score Stability

Runs the same invoice pair through Claude multiple times to measure
score variance. At temperature 0.1, scores should be highly stable.

Metrics:
- Standard deviation per pair (target: <0.05)
- Max score spread per pair
- Recommendation flip rate (same pair gets different recommendations)

Requirements: Aurora DB + Bedrock access (~$0.02 x N_RUNS per pair)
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
from pipeline.engine_c.pass2_analysis import analyze_pair_with_retry

N_RUNS = 5


def run_consistency_eval(n_runs: int = N_RUNS, pair_limit: int = None):
    """
    Run each golden set pair N times and measure score variance.

    Args:
        n_runs: Number of times to analyze each pair (default 5)
        pair_limit: Max pairs to test (to control cost). None = all.
    """
    pairs = load_golden_set()
    pairs = [p for p in pairs if p.get("expected_phase1_pass", True)]

    if pair_limit:
        pairs = pairs[:pair_limit]

    if not pairs:
        print("ERROR: No evaluable pairs found.")
        sys.exit(1)

    conn = get_db_connection()
    print(f"[Consistency Eval] Connected to Aurora.")
    print(f"[Consistency Eval] Pairs: {len(pairs)}, Runs per pair: {n_runs}")
    print(f"[Consistency Eval] Estimated Bedrock calls: {len(pairs) * n_runs}")
    print(f"[Consistency Eval] Estimated cost: ~${len(pairs) * n_runs * 0.02:.2f}\n")

    results = []

    for i, pair in enumerate(pairs, 1):
        id1 = pair["invoice_id_1"]
        id2 = pair["invoice_id_2"]

        inv1 = get_invoice(conn, id1)
        inv2 = get_invoice(conn, id2)
        if not inv1 or not inv2:
            print(f"  [{i}/{len(pairs)}] SKIP {id1} vs {id2} — not in DB")
            continue

        cosine = compute_cosine_similarity(conn, id1, id2) or 0.0

        print(f"  [{i}/{len(pairs)}] {id1} vs {id2} ({n_runs} runs)...", end=" ", flush=True)

        scores = []
        recommendations = []

        for run in range(n_runs):
            analysis = analyze_pair_with_retry(inv1, inv2, cosine)
            scores.append(analysis.get("similarityScore", 0))
            recommendations.append(analysis.get("recommendation", "UNKNOWN"))
            time.sleep(0.5)  # Avoid throttling

        std_dev = statistics.stdev(scores) if len(scores) > 1 else 0
        score_spread = max(scores) - min(scores)
        rec_set = set(recommendations)
        flipped = len(rec_set) > 1

        status = "STABLE" if std_dev < 0.05 else "UNSTABLE"
        print(f"avg={statistics.mean(scores):.3f} std={std_dev:.4f} spread={score_spread:.3f} [{status}]")

        results.append({
            "invoice_id_1": id1,
            "invoice_id_2": id2,
            "label": pair["label"],
            "scores": [round(s, 4) for s in scores],
            "mean_score": round(statistics.mean(scores), 4),
            "std_dev": round(std_dev, 4),
            "score_spread": round(score_spread, 4),
            "recommendations": recommendations,
            "recommendation_flipped": flipped,
            "stable": std_dev < 0.05,
        })

    conn.close()

    # --- Compute aggregate metrics ---
    if not results:
        print("ERROR: No pairs could be evaluated.")
        sys.exit(1)

    avg_std = statistics.mean(r["std_dev"] for r in results)
    max_std = max(r["std_dev"] for r in results)
    flip_count = sum(1 for r in results if r["recommendation_flipped"])
    stable_count = sum(1 for r in results if r["stable"])

    # --- Print results ---
    print("\n" + "=" * 70)
    print("CONSISTENCY RESULTS")
    print("=" * 70)

    print(f"\n{'Pair':<30} {'Mean':<7} {'Std':<7} {'Spread':<8} {'Flipped?':<9} {'Status'}")
    print("-" * 70)
    for r in results:
        id_pair = f"{r['invoice_id_1']} vs {r['invoice_id_2']}"
        if len(id_pair) > 28:
            id_pair = id_pair[:28] + ".."
        flip = "YES" if r["recommendation_flipped"] else "no"
        status = "STABLE" if r["stable"] else "UNSTABLE"
        print(f"{id_pair:<30} {r['mean_score']:<7.3f} {r['std_dev']:<7.4f} "
              f"{r['score_spread']:<8.3f} {flip:<9} {status}")

    print(f"\n--- Summary ---")
    print(f"  Pairs tested:           {len(results)}")
    print(f"  Runs per pair:          {n_runs}")
    print(f"  Stable (std < 0.05):    {stable_count}/{len(results)}")
    print(f"  Recommendation flips:   {flip_count}/{len(results)}")
    print(f"\n--- Key Metrics ---")
    print(f"  Avg std deviation:      {avg_std:.4f}  {'PASS' if avg_std < 0.05 else 'FAIL'}")
    print(f"  Max std deviation:      {max_std:.4f}")
    print(f"  Flip rate:              {flip_count/len(results):.1%}")

    if flip_count > 0:
        print(f"\n--- Recommendation Flips (non-deterministic pairs) ---")
        for r in results:
            if r["recommendation_flipped"]:
                print(f"  {r['invoice_id_1']} vs {r['invoice_id_2']}: {set(r['recommendations'])}")
                print(f"    Scores: {r['scores']}")

    # Save results
    results_dir = ensure_results_dir()
    output = {
        "eval": "consistency",
        "n_runs": n_runs,
        "metrics": {
            "avg_std_dev": round(avg_std, 4),
            "max_std_dev": round(max_std, 4),
            "flip_rate": round(flip_count / len(results), 4),
            "stable_count": stable_count,
            "total_pairs": len(results),
        },
        "results": results,
    }
    output_path = results_dir / "consistency.json"
    output_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nResults saved to: {output_path}")

    return output


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Consistency Evaluation")
    parser.add_argument("--runs", type=int, default=N_RUNS, help="Runs per pair (default 5)")
    parser.add_argument("--limit", type=int, default=None, help="Max pairs to evaluate")
    parser.add_argument("--explain", action="store_true", help="Generate plain-English narrative of results using Claude")
    args = parser.parse_args()

    output = run_consistency_eval(n_runs=args.runs, pair_limit=args.limit)

    if args.explain and output:
        print("\n" + "=" * 70)
        print("EXPLANATION (generated by Claude)")
        print("=" * 70 + "\n")
        explanation = generate_explanation(output, "consistency")
        print(explanation)
