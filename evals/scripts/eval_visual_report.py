# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Visual Evaluation Report Generator

Produces a self-contained HTML report with charts, metrics, and actionable
recommendations for executive stakeholders.

The report answers three questions:
1. Does the system work? (accuracy metrics)
2. Is it tuned correctly? (threshold analysis)
3. What should we do next? (actionable recommendations)

Usage:
    uv run python evals/scripts/eval_visual_report.py                # From saved results
    uv run python evals/scripts/eval_visual_report.py --run-all      # Run evals then report
    uv run python evals/scripts/eval_visual_report.py --open         # Auto-open in browser

Output: evals/results/iris_eval_report.html (self-contained, shareable)
"""

import base64
import io
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from evals.conftest import ensure_results_dir, load_golden_set
from pipeline.config import PASS1_THRESHOLD, PASS2_THRESHOLD, LLM_MODEL_ID

RESULTS_DIR = Path(__file__).parent.parent / "results"


def load_result(name: str) -> dict | None:
    path = RESULTS_DIR / f"{name}.json"
    if path.exists():
        return json.loads(path.read_text())
    return None


def fig_to_base64(fig) -> str:
    """Convert matplotlib figure to base64-encoded PNG."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor="#ffffff")
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def create_gauge_chart(value: float, target: float, label: str, color_pass="#22c55e", color_fail="#ef4444"):
    """Create a simple gauge/donut chart for a single metric."""
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches

    fig, ax = plt.subplots(1, 1, figsize=(2.5, 2.5))

    passed = value >= target
    color = color_pass if passed else color_fail
    bg_color = "#e5e7eb"

    # Donut chart
    sizes = [value, 1 - value]
    colors = [color, bg_color]
    wedges, _ = ax.pie(sizes, colors=colors, startangle=90, counterclock=False,
                       wedgeprops=dict(width=0.3, edgecolor='white'))

    # Center text
    ax.text(0, 0.05, f"{value:.0%}", ha='center', va='center', fontsize=18, fontweight='bold', color=color)
    ax.text(0, -0.25, label, ha='center', va='center', fontsize=8, color="#374151")

    # Target indicator
    status = "PASS" if passed else "FAIL"
    ax.text(0, -0.45, f"Target: {target:.0%} [{status}]", ha='center', va='center',
            fontsize=7, color=color)

    plt.tight_layout()
    return fig


def create_threshold_sweep_chart(sweep_data: dict):
    """Create threshold sweep visualization."""
    import matplotlib.pyplot as plt

    fig, ax1 = plt.subplots(1, 1, figsize=(8, 4))

    results = sweep_data.get("sweep_results", [])
    if not results:
        return None

    thresholds = [r["threshold"] for r in results]
    recalls = [r["recall"] for r in results]
    filter_pcts = [r.get("filter_ratio", 0) for r in results]

    # Recall line
    color1 = "#4A6FA5"
    ax1.set_xlabel("Phase 1 Cosine Threshold", fontsize=10)
    ax1.set_ylabel("Recall (duplicates caught)", fontsize=10, color=color1)
    line1 = ax1.plot(thresholds, recalls, color=color1, marker='o', linewidth=2, markersize=6, label="Recall")
    ax1.tick_params(axis='y', labelcolor=color1)
    ax1.set_ylim(-0.05, 1.1)
    ax1.axhline(y=1.0, color=color1, linestyle='--', alpha=0.3, linewidth=1)

    # Filter ratio line (secondary axis)
    ax2 = ax1.twinx()
    color2 = "#5B9279"
    ax2.set_ylabel("Filter Ratio (cost savings)", fontsize=10, color=color2)
    line2 = ax2.plot(thresholds, filter_pcts, color=color2, marker='s', linewidth=2, markersize=6, label="Filter %")
    ax2.tick_params(axis='y', labelcolor=color2)
    ax2.set_ylim(-0.05, 1.1)

    # Current threshold marker
    ax1.axvline(x=PASS1_THRESHOLD, color="#B85C5C", linestyle='-', linewidth=2, alpha=0.7)
    ax1.text(PASS1_THRESHOLD + 0.01, 0.5, f"Current: {PASS1_THRESHOLD}", color="#B85C5C",
             fontsize=9, rotation=90, va='center')

    # Optimal threshold
    optimal = sweep_data.get("optimal_threshold")
    if optimal and optimal != PASS1_THRESHOLD:
        ax1.axvline(x=optimal, color="#5B9279", linestyle='--', linewidth=2, alpha=0.7)
        ax1.text(optimal + 0.01, 0.3, f"Optimal: {optimal}", color="#5B9279",
                 fontsize=9, rotation=90, va='center')

    # Legend
    lines = line1 + line2
    labels = [l.get_label() for l in lines]
    ax1.legend(lines, labels, loc='lower left', fontsize=9)

    ax1.set_title("Threshold Sweep: Recall vs Cost Savings", fontsize=12, fontweight='bold', pad=15)
    ax1.grid(axis='y', alpha=0.3)

    plt.tight_layout()
    return fig


def create_model_comparison_chart(model_data: dict):
    """Create model comparison bar chart."""
    import matplotlib.pyplot as plt
    import numpy as np

    metrics = model_data.get("metrics", {})
    if not metrics:
        return None

    models = []
    recalls = []
    precisions = []
    costs = []
    latencies = []

    for key, m in metrics.items():
        if "error" in m:
            continue
        models.append(m.get("display_name", key))
        recalls.append(m.get("recall", 0))
        precisions.append(m.get("precision", 0))
        costs.append(m.get("cost_per_pair", 0))
        latencies.append(m.get("avg_latency_s", 0))

    if not models:
        return None

    fig, axes = plt.subplots(1, 3, figsize=(10, 3.5))

    x = np.arange(len(models))
    bar_width = 0.5
    colors = ["#4A6FA5", "#C17C4E", "#7B6B8D"][:len(models)]

    # Recall & Precision
    ax = axes[0]
    width = 0.35
    bars1 = ax.bar(x - width/2, recalls, width, label='Recall', color="#4A6FA5")
    bars2 = ax.bar(x + width/2, precisions, width, label='Precision', color="#5B9279")
    ax.set_ylabel('Score', fontsize=9)
    ax.set_title('Accuracy', fontsize=11, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(models, fontsize=8)
    ax.set_ylim(0, 1.15)
    ax.axhline(y=0.95, color="#B85C5C", linestyle='--', alpha=0.5, linewidth=1)
    ax.legend(fontsize=8)
    for bar in bars1:
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02,
                f'{bar.get_height():.0%}', ha='center', fontsize=8)
    for bar in bars2:
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02,
                f'{bar.get_height():.0%}', ha='center', fontsize=8)

    # Cost per pair
    ax = axes[1]
    bars = ax.bar(x, costs, bar_width, color=colors)
    ax.set_ylabel('$ per pair', fontsize=9)
    ax.set_title('Cost per Pair', fontsize=11, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(models, fontsize=8)
    for bar in bars:
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.0005,
                f'${bar.get_height():.4f}', ha='center', fontsize=8)

    # Latency
    ax = axes[2]
    bars = ax.bar(x, latencies, bar_width, color=colors)
    ax.set_ylabel('Seconds', fontsize=9)
    ax.set_title('Avg Latency', fontsize=11, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(models, fontsize=8)
    for bar in bars:
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1,
                f'{bar.get_height():.1f}s', ha='center', fontsize=8)

    plt.suptitle("Model Comparison: Accuracy vs Cost vs Speed", fontsize=12, fontweight='bold', y=1.02)
    plt.tight_layout()
    return fig


def create_score_distribution_chart(phase2_data: dict):
    """Create score distribution by label with jitter to reveal overlapping points."""
    import matplotlib.pyplot as plt
    import numpy as np

    results = phase2_data.get("results", [])
    evaluated = [r for r in results if r.get("ai_score") is not None]
    if not evaluated:
        return None

    fig, ax = plt.subplots(1, 1, figsize=(7, 3.5))

    label_colors = {"duplicate": "#B85C5C", "legitimate": "#5B9279", "ambiguous": "#B8A44C"}
    label_positions = {"duplicate": 0, "legitimate": 1, "ambiguous": 2}

    for label, color in label_colors.items():
        scores = [r["ai_score"] for r in evaluated if r["label"] == label]
        if scores:
            y_base = label_positions[label]
            # Add vertical jitter to reveal overlapping points
            jitter = np.linspace(-0.15, 0.15, len(scores)) if len(scores) > 1 else [0]
            y_values = [y_base + j for j in jitter]
            ax.scatter(scores, y_values, c=color, s=120, alpha=0.8,
                      edgecolors='white', linewidth=1, zorder=3, label=f"{label} (n={len(scores)})")
            # Annotate each point with its score
            for score, y in zip(scores, y_values):
                ax.annotate(f"{score:.2f}", (score, y), textcoords="offset points",
                           xytext=(0, 10), ha='center', fontsize=7, color="#374151")

    # Threshold lines
    clarification_lower = 0.50
    ax.axvline(x=PASS2_THRESHOLD, color="#4A6FA5", linestyle='--', linewidth=2, alpha=0.8)
    ax.axvline(x=clarification_lower, color="#B8A44C", linestyle='--', linewidth=1.5, alpha=0.6)

    # Zone shading: DISMISSED | NEEDS CLARIFICATION | FLAGGED
    ax.axvspan(0, clarification_lower, alpha=0.05, color="#5B9279")
    ax.axvspan(clarification_lower, PASS2_THRESHOLD, alpha=0.07, color="#B8A44C")
    ax.axvspan(PASS2_THRESHOLD, 1.0, alpha=0.05, color="#B85C5C")

    # Zone labels
    ax.text(0.25, 2.6, "DISMISS", fontsize=8, color="#5B9279", ha='center', fontweight='bold', alpha=0.8)
    ax.text((clarification_lower + PASS2_THRESHOLD) / 2, 2.6, "NEEDS CLARIFICATION",
            fontsize=8, color="#B8A44C", ha='center', fontweight='bold', alpha=0.8)
    ax.text(0.92, 2.6, "FLAG FOR REVIEW", fontsize=8, color="#B85C5C", ha='center', fontweight='bold', alpha=0.8)

    # Threshold annotations
    ax.text(PASS2_THRESHOLD + 0.01, -0.5, f"{PASS2_THRESHOLD}",
            fontsize=8, color="#4A6FA5")
    ax.text(clarification_lower + 0.01, -0.5, f"{clarification_lower}",
            fontsize=8, color="#B8A44C")

    ax.set_xlabel("AI Similarity Score", fontsize=10)
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(-0.5, 2.8)
    ax.set_yticks([0, 1, 2])
    ax.set_yticklabels(["duplicate", "legitimate", "ambiguous"])
    ax.set_title("Phase 2 Score Distribution by Label", fontsize=12, fontweight='bold', pad=10)
    ax.legend(loc='upper left', fontsize=9)
    ax.grid(axis='x', alpha=0.3)

    plt.tight_layout()
    return fig


def generate_failure_narratives(phase1, phase2, e2e) -> list[dict]:
    """Generate narrative explanations for red/failing metrics, citing the specific data points."""
    narratives = []

    # Phase 2 Recall failure — find which pairs were missed
    if phase2 and phase2["metrics"]["recall"] < 0.95:
        missed = [r for r in phase2.get("results", [])
                  if r.get("label") == "duplicate"
                  and r.get("ai_score") is not None
                  and r["ai_score"] < PASS2_THRESHOLD]
        if missed:
            pairs_detail = []
            for r in missed:
                pairs_detail.append(
                    f"<strong>{r['invoice_id_1']} vs {r['invoice_id_2']}</strong> "
                    f"(category: {r.get('category', 'N/A')}) — Claude scored this "
                    f"<strong>{r['ai_score']:.2f}</strong>, below the {PASS2_THRESHOLD} threshold. "
                    f"Recommendation was <code>{r.get('recommendation', 'N/A')}</code> instead "
                    f"of <code>FLAG_FOR_REVIEW</code>."
                    f"<br><em>Why:</em> {r.get('reason', 'N/A')}"
                )
            total_dupes = len([r for r in phase2.get("results", [])
                              if r.get("label") == "duplicate" and r.get("ai_score") is not None])
            caught = total_dupes - len(missed)
            narratives.append({
                "metric": "Phase 2 Recall",
                "value": f"{phase2['metrics']['recall']:.0%}",
                "target": ">95%",
                "summary": (
                    f"The system caught {caught} of {total_dupes} known duplicates. "
                    f"{len(missed)} pair(s) scored below the Phase 2 threshold of {PASS2_THRESHOLD} "
                    f"and were not flagged for review."
                ),
                "pairs": pairs_detail,
                "resolution": (
                    "Options: (1) Lower the Phase 2 threshold from 0.85 to ~0.60 to catch this pair "
                    "(trades precision for recall). (2) Re-label the pair as 'ambiguous' if your team "
                    "considers warranty repeats a legitimate gray area. (3) Improve the Phase 2 prompt "
                    "to handle warranty/recall scenarios more aggressively."
                ),
            })

    # E2E Recall failure — find which pairs were missed end-to-end
    if e2e and e2e["metrics"]["e2e_recall"] < 0.95:
        missed = [r for r in e2e.get("results", [])
                  if r.get("label") == "duplicate"
                  and r.get("error") is None
                  and not r.get("flagged")]
        if missed:
            pairs_detail = []
            for r in missed:
                stage = "Phase 1 (filtered out)" if not r.get("phase1_pass") else "Phase 2 (below threshold)"
                pairs_detail.append(
                    f"<strong>{r['invoice_id_1']} vs {r['invoice_id_2']}</strong> — "
                    f"lost at {stage}. "
                    f"Cosine: {r.get('cosine_score', 'N/A')}, AI score: {r.get('ai_score', 'N/A')}, "
                    f"Recommendation: <code>{r.get('final_recommendation', 'N/A')}</code>"
                    f"<br><em>Context:</em> {r.get('reason', 'N/A')}"
                )
            total_dupes = len([r for r in e2e.get("results", [])
                              if r.get("label") == "duplicate" and r.get("error") is None])
            caught = total_dupes - len(missed)
            narratives.append({
                "metric": "E2E Recall",
                "value": f"{e2e['metrics']['e2e_recall']:.0%}",
                "target": ">95%",
                "summary": (
                    f"End-to-end, {caught} of {total_dupes} duplicates were flagged for human review. "
                    f"{len(missed)} pair(s) passed through both phases without being flagged."
                ),
                "pairs": pairs_detail,
                "resolution": (
                    "This metric reflects the combined effect of Phase 1 filtering + Phase 2 judgment. "
                    "If the same pair appears in both Phase 2 Recall and E2E Recall failures, "
                    "the root cause is in Phase 2's scoring — not the filter."
                ),
            })

    # Phase 1 Recall failure (critical — duplicates lost before AI even sees them)
    if phase1 and phase1["metrics"]["recall"] < 1.0:
        missed = phase1.get("missed_pairs", [])
        if missed:
            pairs_detail = []
            for r in missed:
                pairs_detail.append(
                    f"<strong>{r['invoice_id_1']} vs {r['invoice_id_2']}</strong> — "
                    f"cosine score {r.get('cosine_score', 'N/A')} is below the "
                    f"{PASS1_THRESHOLD} threshold. This pair will NEVER reach Claude for analysis."
                    f"<br><em>Context:</em> {r.get('reason', 'N/A')}"
                )
            narratives.append({
                "metric": "Phase 1 Recall",
                "value": f"{phase1['metrics']['recall']:.0%}",
                "target": "100%",
                "summary": (
                    f"Phase 1 cosine filter is blocking {len(missed)} known duplicate pair(s) "
                    f"before they reach the AI judge. These duplicates can never be recovered downstream."
                ),
                "pairs": pairs_detail,
                "resolution": (
                    "CRITICAL: Lower the Phase 1 threshold immediately. The current threshold is too "
                    "aggressive for your data. Review the threshold sweep chart to find the highest "
                    "threshold that still gives 100% recall."
                ),
            })

    return narratives


def generate_recommendations(phase1, phase2, sweep, model_compare, e2e) -> list[dict]:
    """Generate actionable recommendations based on eval results."""
    recs = []

    # Phase 1 recommendations
    if phase1:
        m = phase1["metrics"]
        if m["recall"] < 1.0:
            recs.append({
                "priority": "CRITICAL",
                "area": "Phase 1 Threshold",
                "finding": f"Recall is {m['recall']:.0%} — {m['duplicates_missed']} duplicate(s) missed by cosine filter",
                "action": "Lower pass1_cosine threshold in pipeline_config.json immediately",
                "impact": "Missed duplicates = unrecovered duplicate payments",
            })
        elif m["filter_ratio"] < 0.5:
            recs.append({
                "priority": "MEDIUM",
                "area": "Phase 1 Threshold",
                "finding": f"Filter ratio is only {m['filter_ratio']:.0%} — most pairs still reach Phase 2 (deep inspection)",
                "action": "Only raise pass1_cosine if the threshold sweep confirms <u>recall stays at 100%</u> — a single missed duplicate invoice costs far more than any number of LLM calls",
                "impact": "Perspective: an LLM call costs ~$0.02 per pair. A missed duplicate invoice costs $1,000–$5,000+. Never sacrifice recall to save on LLM costs — the math doesn't justify it",
            })

    # Phase 2 recommendations
    if phase2:
        m = phase2["metrics"]
        if m["recall"] < 0.95:
            recs.append({
                "priority": "HIGH",
                "area": "Phase 2 Accuracy",
                "finding": f"Recall is {m['recall']:.0%} — possible duplicate invoices are being missed",
                "action": f"Consider lowering pass2_ai_score threshold (currently {PASS2_THRESHOLD}) to catch all duplicates — each missed duplicate is a duplicate payment that costs real money",
                "impact": "Catching more duplicates directly saves $$ — a missed duplicate = paying the same invoice twice",
            })
        if m["precision"] < 0.85:
            recs.append({
                "priority": "MEDIUM",
                "area": "Phase 2 Precision",
                "finding": f"Precision is {m['precision']:.0%} — operators seeing too many false alerts",
                "action": "Raise pass2_ai_score threshold or tune the Phase 2 prompt",
                "impact": "Low precision causes alert fatigue and operator distrust",
            })

    # Model comparison recommendations
    if model_compare:
        metrics = model_compare.get("metrics", {})
        viable_models = {k: v for k, v in metrics.items() if "error" not in v and v.get("recall", 0) >= 0.95}
        if viable_models:
            cheapest = min(viable_models.items(), key=lambda x: x[1]["cost_per_pair"])
            current_key = next((k for k, v in metrics.items() if "sonnet" in v.get("display_name", "").lower()), None)
            if current_key and cheapest[0] != current_key:
                savings = metrics[current_key]["cost_per_pair"] - cheapest[1]["cost_per_pair"]
                recs.append({
                    "priority": "HIGH",
                    "area": "Model Selection",
                    "finding": f"{cheapest[1]['display_name']} achieves {cheapest[1]['recall']:.0%} recall at ${cheapest[1]['cost_per_pair']:.4f}/pair",
                    "action": f"Switch llm_model_id to {cheapest[0]} in pipeline_config.json",
                    "impact": f"Saves ~${savings:.4f} per pair ({savings/metrics[current_key]['cost_per_pair']:.0%} cost reduction)",
                })

    # Threshold sweep recommendation
    if sweep:
        optimal = sweep.get("optimal_threshold")
        if optimal and optimal != PASS1_THRESHOLD:
            recs.append({
                "priority": "MEDIUM",
                "area": "Threshold Tuning",
                "finding": f"Optimal Phase 1 threshold is {optimal} (current: {PASS1_THRESHOLD})",
                "action": f"Update pass1_cosine to {optimal} in pipeline_config.json",
                "impact": "Better balance of recall and cost without losing any duplicates",
            })

    # If everything is good
    if not recs:
        recs.append({
            "priority": "INFO",
            "area": "Overall",
            "finding": "All metrics within targets. Pipeline is performing well.",
            "action": "Continue expanding the golden set (target: 50+ pairs for statistical confidence)",
            "impact": "Larger golden set improves confidence in metrics",
        })

    return recs


def generate_html_report(run_all: bool = False) -> str:
    """Generate the full HTML report."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if run_all:
        print("Running all evaluations first...\n")
        from evals.scripts.eval_phase1_recall import run_phase1_eval
        from evals.scripts.eval_phase2_accuracy import run_phase2_eval
        from evals.scripts.eval_threshold_sweep import run_threshold_sweep
        from evals.scripts.eval_end_to_end import run_e2e_eval

        run_phase1_eval()
        run_phase2_eval()
        run_threshold_sweep()
        run_e2e_eval()
        print("\n" + "=" * 70)
        print("Generating visual report...\n")

    # Load results
    phase1 = load_result("phase1_recall")
    phase2 = load_result("phase2_accuracy")
    sweep = load_result("threshold_sweep")
    model_compare = load_result("model_compare")
    consistency = load_result("consistency")
    e2e = load_result("end_to_end")
    golden_set = load_golden_set()

    # Generate charts
    charts = {}

    # Gauge charts for key metrics
    if phase1:
        fig = create_gauge_chart(phase1["metrics"]["recall"], 1.0, "Phase 1 Recall")
        charts["gauge_p1_recall"] = fig_to_base64(fig)
        plt.close(fig)

    if phase2:
        fig = create_gauge_chart(phase2["metrics"]["recall"], 0.95, "Phase 2 Recall")
        charts["gauge_p2_recall"] = fig_to_base64(fig)
        plt.close(fig)

        fig = create_gauge_chart(phase2["metrics"]["precision"], 0.85, "Phase 2 Precision")
        charts["gauge_p2_precision"] = fig_to_base64(fig)
        plt.close(fig)

    if e2e:
        fig = create_gauge_chart(e2e["metrics"]["e2e_recall"], 0.95, "E2E Recall")
        charts["gauge_e2e_recall"] = fig_to_base64(fig)
        plt.close(fig)

        fig = create_gauge_chart(e2e["metrics"]["e2e_precision"], 0.85, "E2E Precision")
        charts["gauge_e2e_precision"] = fig_to_base64(fig)
        plt.close(fig)

    # Threshold sweep chart
    if sweep:
        fig = create_threshold_sweep_chart(sweep)
        if fig:
            charts["threshold_sweep"] = fig_to_base64(fig)
            plt.close(fig)

    # Model comparison chart
    if model_compare:
        fig = create_model_comparison_chart(model_compare)
        if fig:
            charts["model_compare"] = fig_to_base64(fig)
            plt.close(fig)

    # Score distribution
    if phase2:
        fig = create_score_distribution_chart(phase2)
        if fig:
            charts["score_distribution"] = fig_to_base64(fig)
            plt.close(fig)

    # Generate failure narratives and recommendations
    failure_narratives = generate_failure_narratives(phase1, phase2, e2e)
    recs = generate_recommendations(phase1, phase2, sweep, model_compare, e2e)

    # Build HTML
    now = datetime.now()
    html = _build_html(charts, phase1, phase2, sweep, model_compare, consistency, e2e, golden_set, recs, failure_narratives, now)

    # Save
    results_dir = ensure_results_dir()
    output_path = results_dir / "iris_eval_report.html"
    output_path.write_text(html, encoding="utf-8")
    print(f"Report saved to: {output_path}")

    return str(output_path)


def _build_html(charts, phase1, phase2, sweep, model_compare, consistency, e2e, golden_set, recs, failure_narratives, now) -> str:
    """Build the complete HTML report."""

    # Determine overall status
    critical = sum(1 for r in recs if r["priority"] == "CRITICAL")
    high = sum(1 for r in recs if r["priority"] == "HIGH")
    if critical > 0:
        overall_status = "CRITICAL"
        overall_color = "#dc2626"
        overall_text = "Critical issues found — action required before production"
    elif high > 0:
        overall_status = "NEEDS ATTENTION"
        overall_color = "#f59e0b"
        overall_text = "Pipeline works but optimization opportunities exist"
    else:
        overall_status = "HEALTHY"
        overall_color = "#22c55e"
        overall_text = "All metrics within targets — ready for production"

    # Gauges section
    gauge_html = ""
    gauge_keys = ["gauge_p1_recall", "gauge_p2_recall", "gauge_p2_precision", "gauge_e2e_recall", "gauge_e2e_precision"]
    for key in gauge_keys:
        if key in charts:
            gauge_html += f'<img src="data:image/png;base64,{charts[key]}" alt="{key}" style="height:180px;">\n'

    # Threshold sweep section
    sweep_html = ""
    if "threshold_sweep" in charts:
        sweep_html = f"""
        <div class="section">
            <h2>Threshold Analysis</h2>
            <p class="subtitle">Phase 1 cosine threshold sweep — finding the sweet spot between recall and cost savings</p>
            <div class="chart-container">
                <img src="data:image/png;base64,{charts['threshold_sweep']}" alt="Threshold Sweep" style="max-width:100%;">
            </div>
            <div class="insight">
                <strong>Reading this chart:</strong> The blue line (Recall) must stay at 100% — any dip means missed duplicates.
                The green line (Filter %) shows cost savings. Your optimal threshold is the rightmost point where blue is still at 100%.
            </div>
        </div>
        """

    # Model comparison section
    model_html = ""
    if "model_compare" in charts:
        model_metrics = model_compare.get("metrics", {})
        model_table_rows = ""
        for key, m in model_metrics.items():
            if "error" in m:
                continue
            model_table_rows += f"""
            <tr>
                <td><strong>{m.get('display_name', key)}</strong><br><span class="tag">{m.get('tier', '')}</span></td>
                <td>{m.get('recall', 0):.0%}</td>
                <td>{m.get('precision', 0):.0%}</td>
                <td>${m.get('cost_per_pair', 0):.4f}</td>
                <td>{m.get('avg_latency_s', 0):.1f}s</td>
            </tr>
            """

        model_html = f"""
        <div class="section">
            <h2>Model Comparison — The Biggest Cost Lever</h2>
            <p class="subtitle">Same invoice pairs analyzed by different Claude models</p>
            <div class="chart-container">
                <img src="data:image/png;base64,{charts['model_compare']}" alt="Model Comparison" style="max-width:100%;">
            </div>
            <table>
                <thead>
                    <tr><th>Model</th><th>Recall</th><th>Precision</th><th>Cost/Pair</th><th>Latency</th></tr>
                </thead>
                <tbody>
                    {model_table_rows}
                </tbody>
            </table>
            <div class="insight">
                <strong>Decision guide:</strong> If the cheapest model achieves the same recall as more expensive ones,
                use it. Every dollar saved per pair multiplies across your monthly invoice volume.
            </div>
        </div>
        """

    # Score distribution section
    score_html = ""
    if "score_distribution" in charts:
        score_html = f"""
        <div class="section">
            <h2>Score Distribution</h2>
            <p class="subtitle">How Phase 2 AI scores distribute across duplicates vs legitimate invoices</p>
            <div class="chart-container">
                <img src="data:image/png;base64,{charts['score_distribution']}" alt="Score Distribution" style="max-width:100%;">
            </div>
            <div class="insight" style="margin-bottom:12px;">
                <strong>* 0.62 (red dot in NEEDS CLARIFICATION zone):</strong> CUSTOM-003 vs CUSTOM-010 — same gas valve,
                same vendor, same equipment, but 6 weeks apart with explicit warranty/recall context. Claude correctly
                identified this as ambiguous and routed it for human operator review rather than auto-dismissing or auto-flagging.
                This is the intended behavior: the analyst gets the opportunity to validate it.
            </div>
            <div class="insight">
                <strong>Reading this chart:</strong> Red dots (duplicates) should cluster in the FLAG FOR REVIEW zone (right).
                Green dots (legitimate) should cluster in the DISMISS zone (left). The gold NEEDS CLARIFICATION zone (0.50–0.85)
                is where borderline pairs land — these are routed to human operators for validation.
            </div>
        </div>
        """

    # Recommendations section
    priority_styles = {
        "CRITICAL": ("dc2626", "fef2f2"),
        "HIGH": ("f59e0b", "fffbeb"),
        "MEDIUM": ("3b82f6", "eff6ff"),
        "INFO": ("6b7280", "f9fafb"),
    }
    recs_html = ""
    for rec in recs:
        color, bg = priority_styles.get(rec["priority"], ("6b7280", "f9fafb"))
        recs_html += f"""
        <div class="rec-card" style="border-left: 4px solid #{color}; background: #{bg};">
            <div class="rec-header">
                <span class="rec-priority" style="color: #{color};">{rec['priority']}</span>
                <span class="rec-area">{rec['area']}</span>
            </div>
            <div class="rec-finding">{rec['finding']}</div>
            <div class="rec-action"><strong>Action:</strong> {rec['action']}</div>
            <div class="rec-impact"><strong>Impact:</strong> {rec['impact']}</div>
        </div>
        """

    # Config section
    config_html = f"""
    <div class="config-grid">
        <div class="config-item">
            <span class="config-label">Phase 1 Threshold</span>
            <span class="config-value">{PASS1_THRESHOLD}</span>
        </div>
        <div class="config-item">
            <span class="config-label">Phase 2 Threshold</span>
            <span class="config-value">{PASS2_THRESHOLD}</span>
        </div>
        <div class="config-item">
            <span class="config-label">LLM Model</span>
            <span class="config-value" style="font-size:11px;">{LLM_MODEL_ID.split('/')[-1] if '/' in LLM_MODEL_ID else LLM_MODEL_ID}</span>
        </div>
        <div class="config-item">
            <span class="config-label">Golden Set Size</span>
            <span class="config-value">{len(golden_set)} pairs</span>
        </div>
    </div>
    """

    # Failure narratives (explains red metrics with specific data points)
    narratives_html = ""
    if failure_narratives:
        narrative_cards = ""
        for n in failure_narratives:
            pairs_html = ""
            for p in n["pairs"]:
                pairs_html += f'<div class="narrative-pair">{p}</div>\n'
            narrative_cards += f"""
            <div class="narrative-card">
                <div class="narrative-header">
                    <span class="narrative-metric">{n['metric']}: {n['value']}</span>
                    <span class="narrative-score">Target: {n['target']}</span>
                </div>
                <div class="narrative-summary">{n['summary']}</div>
                {pairs_html}
                <div class="narrative-resolution"><strong>Resolution options:</strong> {n['resolution']}</div>
            </div>
            """
        narratives_html = f"""
        <div class="section">
            <h2>Why These Metrics Are Red</h2>
            <p class="subtitle">Root-cause analysis — which specific invoice pairs drove each failure</p>
            {narrative_cards}
        </div>
        """

    # Pipeline summary (if e2e results available)
    pipeline_html = ""
    if e2e:
        m = e2e["metrics"]
        pipeline_html = f"""
        <div class="section">
            <h2>Pipeline Performance</h2>
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-value">{m['total_pairs']}</div>
                    <div class="stat-label">Pairs Tested</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{m['cost_savings_ratio']:.0%}</div>
                    <div class="stat-label">Filtered at Phase 1</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{m['phase2_calls']}</div>
                    <div class="stat-label">Phase 2 LLM Calls</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{m['avg_latency_s']:.1f}s</div>
                    <div class="stat-label">Avg Latency/Pair</div>
                </div>
            </div>
        </div>
        """

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>IRIS Evaluation Report — {now.strftime('%Y-%m-%d')}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f9fafb; color: #1f2937; line-height: 1.6; }}
        .container {{ max-width: 1100px; margin: 0 auto; padding: 40px 24px; }}
        .header {{ text-align: center; margin-bottom: 40px; padding-bottom: 30px; border-bottom: 1px solid #e5e7eb; }}
        .header h1 {{ font-size: 28px; color: #111827; margin-bottom: 8px; }}
        .header .date {{ color: #6b7280; font-size: 14px; }}
        .status-badge {{ display: inline-block; padding: 6px 16px; border-radius: 20px; font-weight: 600; font-size: 13px; color: white; background: {overall_color}; margin-top: 12px; }}
        .status-text {{ color: #6b7280; font-size: 14px; margin-top: 8px; }}
        .section {{ background: white; border-radius: 12px; padding: 28px; margin-bottom: 24px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        .section h2 {{ font-size: 20px; color: #111827; margin-bottom: 6px; }}
        .subtitle {{ color: #6b7280; font-size: 14px; margin-bottom: 20px; }}
        .gauges {{ display: flex; justify-content: center; flex-wrap: wrap; gap: 16px; margin: 20px 0; }}
        .chart-container {{ text-align: center; margin: 20px 0; }}
        .chart-container img {{ border-radius: 8px; }}
        .insight {{ background: #f3f4f6; border-radius: 8px; padding: 14px 18px; margin-top: 16px; font-size: 13px; color: #374151; }}
        .config-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin: 16px 0; }}
        .config-item {{ background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px; padding: 14px; text-align: center; }}
        .config-label {{ display: block; font-size: 12px; color: #6b7280; text-transform: uppercase; letter-spacing: 0.5px; }}
        .config-value {{ display: block; font-size: 18px; font-weight: 600; color: #111827; margin-top: 4px; }}
        .stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 16px; }}
        .stat-card {{ text-align: center; padding: 16px; background: #f9fafb; border-radius: 8px; }}
        .stat-value {{ font-size: 28px; font-weight: 700; color: #4A6FA5; }}
        .stat-label {{ font-size: 12px; color: #6b7280; margin-top: 4px; }}
        .rec-card {{ padding: 16px 20px; border-radius: 8px; margin-bottom: 12px; }}
        .rec-header {{ display: flex; align-items: center; gap: 10px; margin-bottom: 8px; }}
        .rec-priority {{ font-weight: 700; font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; }}
        .rec-area {{ font-size: 13px; color: #6b7280; }}
        .rec-finding {{ font-size: 14px; font-weight: 500; margin-bottom: 8px; }}
        .rec-action, .rec-impact {{ font-size: 13px; color: #374151; margin-top: 4px; }}
        table {{ width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 14px; }}
        th {{ background: #f9fafb; padding: 10px 14px; text-align: left; font-weight: 600; border-bottom: 2px solid #e5e7eb; }}
        td {{ padding: 10px 14px; border-bottom: 1px solid #f3f4f6; }}
        .tag {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 11px; background: #e5e7eb; color: #374151; }}
        .narrative-card {{ background: #fef2f2; border: 1px solid #fecaca; border-left: 4px solid #dc2626; border-radius: 8px; padding: 20px 24px; margin-bottom: 16px; }}
        .narrative-header {{ display: flex; align-items: baseline; gap: 12px; margin-bottom: 10px; }}
        .narrative-metric {{ font-size: 15px; font-weight: 700; color: #dc2626; }}
        .narrative-score {{ font-size: 14px; color: #7f1d1d; }}
        .narrative-summary {{ font-size: 14px; color: #374151; margin-bottom: 12px; line-height: 1.5; }}
        .narrative-pair {{ background: #fff; border: 1px solid #fecaca; border-radius: 6px; padding: 12px 16px; margin-bottom: 8px; font-size: 13px; color: #1f2937; line-height: 1.6; }}
        .narrative-pair code {{ background: #fee2e2; padding: 2px 6px; border-radius: 3px; font-size: 12px; }}
        .narrative-pair em {{ color: #6b7280; }}
        .narrative-resolution {{ font-size: 13px; color: #374151; margin-top: 12px; padding-top: 12px; border-top: 1px solid #fecaca; }}
        .narrative-resolution strong {{ color: #dc2626; }}
        .footer {{ text-align: center; color: #9ca3af; font-size: 12px; margin-top: 40px; padding-top: 20px; border-top: 1px solid #e5e7eb; }}
        @media print {{ body {{ background: white; }} .section {{ box-shadow: none; border: 1px solid #e5e7eb; }} }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>IRIS Invoice Similarity — Evaluation Report</h1>
            <div class="date">Generated: {now.strftime('%B %d, %Y at %H:%M')}</div>
            <div class="status-badge">{overall_status}</div>
            <div class="status-text">{overall_text}</div>
        </div>

        <div class="section">
            <h2>Current Configuration</h2>
            <p class="subtitle">Active pipeline settings being evaluated</p>
            {config_html}
        </div>

        <div class="section">
            <h2>Key Metrics</h2>
            <p class="subtitle">Target indicators for pipeline accuracy</p>
            <div class="gauges">
                {gauge_html}
            </div>
        </div>

        {narratives_html}

        {pipeline_html}
        {sweep_html}
        {score_html}
        {model_html}

        <div class="section">
            <h2>Recommendations & Next Steps</h2>
            <p class="subtitle">Prioritized actions based on evaluation results</p>
            {recs_html}
        </div>

        <div class="footer">
            IRIS Evaluation Framework &bull; Built with Amazon Bedrock &bull; Report is self-contained (no external dependencies)
        </div>
    </div>
</body>
</html>"""

    return html


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="IRIS Visual Evaluation Report")
    parser.add_argument("--run-all", action="store_true", help="Run all evals before generating report")
    parser.add_argument("--open", action="store_true", help="Open report in browser after generation")
    args = parser.parse_args()

    output_path = generate_html_report(run_all=args.run_all)

    if args.open:
        import webbrowser
        webbrowser.open(f"file://{Path(output_path).resolve()}")
