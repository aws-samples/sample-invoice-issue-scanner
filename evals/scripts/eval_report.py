# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Evaluation Report Generator

Aggregates results from all eval layers into a single summary.
Can run all evals fresh or report on previously saved results.

Usage:
    uv run python evals/scripts/eval_report.py              # Report from saved results
    uv run python evals/scripts/eval_report.py --run-all    # Run all evals then report
"""

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from evals.conftest import ensure_results_dir, generate_explanation, load_golden_set

RESULTS_DIR = Path(__file__).parent.parent / "results"


def load_result(name: str) -> dict | None:
    """Load a saved eval result file."""
    path = RESULTS_DIR / f"{name}.json"
    if path.exists():
        return json.loads(path.read_text())
    return None


def run_report(run_all: bool = False):
    """Generate aggregate report from all eval results."""
    if run_all:
        print("Running all evaluations...\n")
        from evals.scripts.eval_phase1_recall import run_phase1_eval
        from evals.scripts.eval_phase2_accuracy import run_phase2_eval
        from evals.scripts.eval_end_to_end import run_e2e_eval

        run_phase1_eval()
        print("\n" + "=" * 80 + "\n")
        run_phase2_eval()
        print("\n" + "=" * 80 + "\n")
        run_e2e_eval()
        print("\n" + "=" * 80 + "\n")

    # Load all available results
    phase1 = load_result("phase1_recall")
    phase2 = load_result("phase2_accuracy")
    consistency = load_result("consistency")
    sweep = load_result("threshold_sweep")
    e2e = load_result("end_to_end")

    golden_set = load_golden_set()

    print("=" * 70)
    print("IRIS EVALUATION REPORT")
    print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    print(f"\nGolden Set: {len(golden_set)} labeled pairs")
    labels = {}
    for p in golden_set:
        labels[p["label"]] = labels.get(p["label"], 0) + 1
    for label, count in sorted(labels.items()):
        print(f"  {label}: {count}")

    # Summary table
    print(f"\n{'Metric':<35} {'Value':<12} {'Target':<12} {'Status'}")
    print("-" * 70)

    rows = []

    if phase1:
        m = phase1["metrics"]
        rows.append(("Phase 1 Recall", f"{m['recall']:.1%}", "100%",
                     "PASS" if m["recall"] == 1.0 else "FAIL"))
        rows.append(("Phase 1 Filter Ratio", f"{m['filter_ratio']:.1%}", "70-90%",
                     "PASS" if 0.5 <= m["filter_ratio"] <= 0.95 else "CHECK"))

    if phase2:
        m = phase2["metrics"]
        rows.append(("Phase 2 Recall", f"{m['recall']:.1%}", ">95%",
                     "PASS" if m["recall"] >= 0.95 else "FAIL"))
        rows.append(("Phase 2 Precision", f"{m['precision']:.1%}", ">85%",
                     "PASS" if m["precision"] >= 0.85 else "FAIL"))
        rows.append(("Score Calibration", f"{m['calibration']:.1%}", ">80%",
                     "PASS" if m["calibration"] >= 0.80 else "CHECK"))
        rows.append(("Recommendation Accuracy", f"{m['recommendation_accuracy']:.1%}", ">80%",
                     "PASS" if m["recommendation_accuracy"] >= 0.80 else "CHECK"))

    if consistency:
        m = consistency["metrics"]
        rows.append(("Score Consistency (avg std)", f"{m['avg_std_dev']:.4f}", "<0.05",
                     "PASS" if m["avg_std_dev"] < 0.05 else "FAIL"))
        rows.append(("Recommendation Flip Rate", f"{m['flip_rate']:.1%}", "<10%",
                     "PASS" if m["flip_rate"] < 0.10 else "FAIL"))

    if e2e:
        m = e2e["metrics"]
        rows.append(("E2E Recall", f"{m['e2e_recall']:.1%}", ">95%",
                     "PASS" if m["e2e_recall"] >= 0.95 else "FAIL"))
        rows.append(("E2E Precision", f"{m['e2e_precision']:.1%}", ">85%",
                     "PASS" if m["e2e_precision"] >= 0.85 else "FAIL"))
        rows.append(("Avg Latency", f"{m['avg_latency_s']:.1f}s", "<60s",
                     "PASS" if m["avg_latency_s"] < 60 else "CHECK"))
        rows.append(("Cost Savings (Phase 1 filter)", f"{m['cost_savings_ratio']:.1%}", ">50%",
                     "PASS" if m["cost_savings_ratio"] >= 0.50 else "CHECK"))

    if sweep:
        opt = sweep.get("optimal_threshold")
        if opt:
            rows.append(("Optimal Phase 1 Threshold", f"{opt:.2f}", "-", "INFO"))

    for metric, value, target, status in rows:
        icon = {"PASS": "PASS", "FAIL": "FAIL", "CHECK": "CHECK", "INFO": "INFO"}[status]
        print(f"  {metric:<33} {value:<12} {target:<12} {icon}")

    # Overall assessment
    fails = sum(1 for _, _, _, s in rows if s == "FAIL")
    checks = sum(1 for _, _, _, s in rows if s == "CHECK")

    print(f"\n--- Overall ---")
    if fails == 0 and checks == 0:
        print("  All metrics PASS. Pipeline is performing within targets.")
    elif fails == 0:
        print(f"  No failures. {checks} metric(s) warrant review (CHECK).")
    else:
        print(f"  {fails} FAILURE(s) detected. Review before production deployment.")

    # Missing evals
    missing = []
    if not phase1:
        missing.append("phase1_recall")
    if not phase2:
        missing.append("phase2_accuracy")
    if not consistency:
        missing.append("consistency")
    if not sweep:
        missing.append("threshold_sweep")
    if not e2e:
        missing.append("end_to_end")

    if missing:
        print(f"\n  Missing evals (run individually or use --run-all): {', '.join(missing)}")

    # Save aggregate report
    results_dir = ensure_results_dir()
    report = {
        "generated_at": datetime.now().isoformat(),
        "golden_set_size": len(golden_set),
        "label_distribution": labels,
        "metrics": {row[0]: {"value": row[1], "target": row[2], "status": row[3]} for row in rows},
        "failures": fails,
        "checks": checks,
    }
    output_path = results_dir / "report.json"
    output_path.write_text(json.dumps(report, indent=2))
    print(f"\nReport saved to: {output_path}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="IRIS Evaluation Report")
    parser.add_argument("--run-all", action="store_true", help="Run all evals before reporting")
    parser.add_argument("--explain", action="store_true", help="Generate plain-English narrative of results using Claude")
    args = parser.parse_args()

    run_report(run_all=args.run_all)

    if args.explain:
        results_dir = ensure_results_dir()
        report_path = results_dir / "report.json"
        if report_path.exists():
            import json as _json
            report_data = _json.loads(report_path.read_text())
            print("\n" + "=" * 70)
            print("EXPLANATION (generated by Claude)")
            print("=" * 70 + "\n")
            explanation = generate_explanation(report_data, "aggregate_report")
            print(explanation)
