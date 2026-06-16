<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Evaluation Framework

Structured evaluation suite for the two-phase AI similarity detection pipeline.
Measure accuracy, tune thresholds, and pick the optimal LLM model for your invoice data.

---

## Quick Start

```bash
# 1. Load eval invoices into Aurora (one-time setup)
uv run python evals/golden_set/load_eval_invoices.py

# 2. Run Phase 1 recall (free — SQL/pgvector only)
uv run python evals/scripts/eval_phase1_recall.py

# 3. Find optimal cosine threshold (free — SQL only)
uv run python evals/scripts/eval_threshold_sweep.py

# 4. Evaluate Phase 2 accuracy (Bedrock calls, ~$0.02/pair)
uv run python evals/scripts/eval_phase2_accuracy.py

# 5. Generate full HTML report with charts
uv run python evals/scripts/eval_visual_report.py --run-all --open
```

---

## Overview

The pipeline makes cost-impacting decisions: flag an invoice as duplicate and a vendor doesn't get paid; miss a duplicate and you pay twice. This framework gives you:

- **Confidence** — quantitative proof the system works on your data
- **Tuning** — data-driven threshold selection instead of guesswork
- **Cost control** — pick the cheapest LLM model that meets your accuracy target
- **Monitoring** — detect accuracy drift as invoice patterns change

---

## How the Pipeline Works (Evaluation Context)

```text
Invoice Pair → [Phase 1: Cosine Similarity] → [Phase 2: Claude Analysis] → Recommendation
                    ↑ Lever 1                       ↑ Lever 2 & 3
                    Cosine threshold                 AI score threshold + Model choice
```

Three levers control accuracy, cost, and operator experience:

| Lever | Parameter | Current Value | What It Controls |
|-------|-----------|---------------|-----------------|
| 1 | `pass1_cosine` | 0.50 | How many pairs reach Phase 2 (cost gate) |
| 2 | `pass2_ai_score` | 0.85 | What gets flagged for human review (alert volume) |
| 3 | Model choice | Sonnet 4.6 | Quality vs cost of each Phase 2 analysis |

> **Key insight**: A duplicate missed at Phase 1 is unrecoverable — it never reaches Claude.
> Always prioritize 100% recall at Phase 1, even if it means more Phase 2 calls.

---

## File Structure

```text
evals/
├── golden_set/
│   ├── labeled_pairs.json       # Ground truth: 14 labeled duplicate/legitimate/ambiguous pairs
│   ├── eval_invoices.json       # Dedicated eval invoices (CUSTOM-001 to CUSTOM-012)
│   ├── load_eval_invoices.py    # Load eval invoices into Aurora
│   ├── reset_eval_invoices.py   # Remove eval invoices from Aurora (cleanup)
│   └── README.md                # Labeling guide and schema documentation
├── scripts/
│   ├── eval_phase1_recall.py    # Phase 1 cosine pre-filter recall (free, SQL only)
│   ├── eval_phase2_accuracy.py  # Phase 2 Claude judge precision/recall
│   ├── eval_threshold_sweep.py  # Sweep cosine thresholds to find optimal cutoff
│   ├── eval_model_compare.py    # Compare Haiku/Sonnet/Opus accuracy and cost
│   ├── eval_consistency.py      # Score stability across repeated runs
│   ├── eval_end_to_end.py       # Full pipeline precision/recall/latency
│   ├── eval_report.py           # Aggregate metrics into CLI summary
│   └── eval_visual_report.py    # Executive HTML report with charts
├── eval_interactive.ipynb       # Interactive notebook for exploration
├── eval-script.md               # Presenter talk track for eval walkthrough
├── evals-faq.md                 # FAQ on Phase 2 scoring consistency approaches
├── conftest.py                  # Shared fixtures (DB connection, helpers)
├── results/                     # JSON + HTML outputs from each eval run
└── README.md                    # This file
```

---

## Prerequisites

Before running any eval scripts, ensure you have:

1. **Aurora PostgreSQL** — running with the `invoices` table seeded and embeddings generated
2. **AWS credentials** — with Bedrock access to Titan Embeddings and Claude models
3. **Python environment** — set up from project root:

   ```bash
   uv sync
   ```

4. **Eval invoices loaded** — the golden set references 12 dedicated eval records (CUSTOM-001 through CUSTOM-012):

   ```bash
   uv run python evals/golden_set/load_eval_invoices.py
   ```

To verify the eval invoices exist in your database:

```bash
uv run python evals/scripts/eval_phase1_recall.py
```

If any pairs show `MISSING`, re-run the loader above.

---

## Step-by-Step Evaluation Guide

### Step 1: Understand the Golden Set

The golden set (`golden_set/labeled_pairs.json`) defines invoice pairs with known outcomes. Each pair has:

| Field | Purpose |
|-------|---------|
| `invoice_id_1`, `invoice_id_2` | The two invoices to compare |
| `label` | Ground truth: `duplicate`, `legitimate`, or `ambiguous` |
| `reason` | Human rationale for the label |
| `category` | Type of pair (e.g., `same_work_different_wording`, `continuation_vs_duplicate`) |
| `expected_phase1_pass` | Should this pair survive the cosine filter? |
| `expected_phase2_score_range` | Expected AI score range `[min, max]` |
| `expected_recommendation` | `FLAG_FOR_REVIEW`, `DISMISS`, or `NEEDS_CLARIFICATION` |

The repo ships with 14 synthetic pairs (12 invoices) covering 10 categories:

- **Duplicates (5 pairs):** same work different wording, resubmission with abbreviated text, warranty/recall repeat
- **Legitimate (7 pairs):** continuation visits, same vendor different equipment, different vendor/site, same equipment different repair, related but separate repairs
- **Ambiguous (2 pairs):** similar repair on different unit, same unit different component

To expand with your own data, see `golden_set/README.md` for the labeling guide.

---

### Step 2: Validate Phase 1 Recall

**Cost: Free** (SQL/pgvector math only)

```bash
uv run python evals/scripts/eval_phase1_recall.py
```

**What it does**: Computes cosine similarity for every golden pair and checks if the current threshold catches all true duplicates.

**Pass criteria**:

- Recall = 100% (every duplicate pair scores above `pass1_cosine` threshold)

**If recall < 100%**: The threshold is too high for your data — proceed to Step 3 to find the optimal value.

---

### Step 3: Find the Optimal Phase 1 Threshold

**Cost: Free** (SQL only)

```bash
uv run python evals/scripts/eval_threshold_sweep.py
```

**What it does**: Sweeps cosine thresholds from 0.30 to 0.80 and reports recall + filter ratio at each level.

**What to look for**:

- The **highest** threshold that still achieves 100% recall
- The filter ratio at that threshold (higher = fewer Phase 2 calls = lower cost)

**After running**: Update `pipeline/pipeline_config.json` → `thresholds.pass1_cosine` with the optimal value.

---

### Step 4: Evaluate Phase 2 Accuracy

**Cost: ~$0.02/pair** (Bedrock Claude calls)

```bash
# Live Bedrock calls
uv run python evals/scripts/eval_phase2_accuracy.py

# Or use cached results from previous pipeline runs
uv run python evals/scripts/eval_phase2_accuracy.py --cached
```

**What it does**: Sends pairs that pass Phase 1 to Claude for pairwise analysis, then measures precision/recall against the golden set labels.

**Pass criteria**:

- Recall > 95% (Claude catches true duplicates)
- Precision > 85% (flagged pairs are mostly real duplicates)
- Zero false positives on high-confidence legitimate pairs

---

### Step 5: Compare Models (Cost Optimization)

**Cost**: ~$0.02–0.10/pair per model

```bash
# Compare Haiku and Sonnet (recommended starting point)
uv run python evals/scripts/eval_model_compare.py --models haiku,sonnet

# Include Opus for the full picture
uv run python evals/scripts/eval_model_compare.py --models haiku,sonnet,opus

# Limit pairs to control cost during exploration
uv run python evals/scripts/eval_model_compare.py --models haiku,sonnet --limit 5
```

**What it does**: Runs the same golden pairs through each model and compares accuracy, latency, and cost per pair.

**Decision matrix**:

| Haiku Recall | Sonnet Recall | Recommendation |
|-------------|---------------|----------------|
| = Sonnet | — | Use Haiku (cheapest) |
| < Sonnet but > 95% | >= 95% | Use Haiku (good enough) |
| < 95% | >= 95% | Use Sonnet (accuracy matters) |
| < 95% | < 95% | Use Opus or tune prompts |

> **Pricing effective as of June 2026.** Always verify current rates at
> [Amazon Bedrock Pricing](https://aws.amazon.com/bedrock/pricing/) before making cost decisions.
> The `eval_model_compare.py` script reports actual cost per pair in its output.

---

### Step 6: Check Score Consistency (Optional)

**Cost: ~$0.10/pair** (multiple Bedrock calls per pair)

```bash
# Run each pair 5 times to check score stability
uv run python evals/scripts/eval_consistency.py --runs 5

# Limit to 3 pairs to save cost
uv run python evals/scripts/eval_consistency.py --runs 5 --limit 3
```

**What it does**: Calls Claude multiple times per pair to measure score variance. At temperature 0.1, scores should be highly stable.

**Pass criteria**:

- Standard deviation < 0.05 per pair
- Zero recommendation "flips" (same pair getting different recommendations across runs)

---

### Step 7: Run End-to-End Evaluation

**Cost**: ~$0.02/pair

```bash
uv run python evals/scripts/eval_end_to_end.py
```

**What it does**: Runs the full pipeline (Phase 1 filter → Phase 2 analysis → recommendation) and measures combined precision, recall, latency, and cost savings from Phase 1 filtering.

**Pass criteria**:

- E2E Recall > 95%
- E2E Precision > 85%
- Latency per pair < 60s
- Phase 1 cost savings > 50%

---

### Step 8: Generate Reports

**CLI summary** (text output):

```bash
# Report from saved results
uv run python evals/scripts/eval_report.py

# Run all evals fresh, then report
uv run python evals/scripts/eval_report.py --run-all
```

**Executive HTML report** (charts + recommendations):

```bash
# Generate from saved results
uv run python evals/scripts/eval_visual_report.py

# Run all evals then generate
uv run python evals/scripts/eval_visual_report.py --run-all

# Generate and open in browser
uv run python evals/scripts/eval_visual_report.py --open
```

The HTML report (`evals/results/iris_eval_report.html`) is self-contained — share it directly with stakeholders. It includes:

- Metric gauges (recall, precision)
- Threshold sweep chart
- Model comparison (accuracy, cost, latency)
- Score distribution scatter plot
- Prioritized recommendations

---

## AI-Generated Explanations (`--explain`)

Every eval script supports an `--explain` flag that calls Claude to generate a plain-English narrative of the results. This is designed for non-technical stakeholders (facilities managers, AP teams) who need to understand what the numbers mean without ML jargon.

```bash
# Phase 1 with narrative explanation
uv run python evals/scripts/eval_phase1_recall.py --explain

# Threshold sweep with explanation
uv run python evals/scripts/eval_threshold_sweep.py --explain

# Phase 2 with explanation
uv run python evals/scripts/eval_phase2_accuracy.py --explain

# Model comparison with explanation
uv run python evals/scripts/eval_model_compare.py --models haiku,sonnet --explain

# Full report with explanation
uv run python evals/scripts/eval_report.py --run-all --explain
```

The explanation adds one Bedrock call (~5 seconds) at the end of the eval run. It covers:

- What was tested and why it matters (in business terms)
- Key findings — what passed, what failed, what needs attention
- Specific action items with invoice IDs referenced
- A one-line verdict: is the system ready, or does it need tuning?

---

## Interactive Notebook

For exploratory analysis or live walkthroughs, use the Jupyter notebook:

```bash
uv run jupyter notebook evals/eval_interactive.ipynb
```

The notebook covers the same workflow as the CLI scripts but in an interactive, cell-by-cell format. Use it when you want to:

- Tweak a threshold and immediately see the impact
- Visualize score distributions
- Experiment with model choices in real time

---

## Expanding the Golden Set

The shipped synthetic data (14 pairs) validates that the framework works end-to-end. For production-grade evaluation, expand to 50+ pairs from your real invoice data.

**Good pairs to label**:

- Duplicates your team caught manually in the past
- Similar-looking invoices that turned out to be different work (continuation visits, different equipment)
- Cases where your team debated or needed vendor clarification

**Process**:

1. Add invoice records to `golden_set/eval_invoices.json` (follow existing schema)
2. Run `uv run python evals/golden_set/load_eval_invoices.py` to load them into Aurora
3. Add labeled pairs to `golden_set/labeled_pairs.json`
4. Re-run the eval suite — zero code changes needed

To remove eval data from the database:

```bash
uv run python evals/golden_set/reset_eval_invoices.py
```

---

## Applying Tuned Settings

After evaluation, update `pipeline/pipeline_config.json` with your optimal values:

```json
{
  "thresholds": {
    "pass1_cosine": 0.55,
    "pass2_ai_score": 0.85,
    "lookback_days": 90
  },
  "models": {
    "embedding_model_id": "amazon.titan-embed-text-v2:0",
    "llm_model_id": "us.anthropic.claude-haiku-4-5",
    "aws_region": "us-west-2"
  }
}
```

Changes take effect immediately on the next pipeline run — no code changes required.

---

## Metrics Reference

| Metric | Definition | Target | Why It Matters |
|--------|-----------|--------|----------------|
| **Phase 1 Recall** | % of true duplicates surviving cosine filter | 100% | A miss here is unrecoverable |
| **Phase 1 Filter Ratio** | % of pairs eliminated before Phase 2 | 70–90% | Direct cost savings |
| **Phase 2 Recall** | % of true duplicates Claude flags | >95% | Money at stake |
| **Phase 2 Precision** | % of flagged pairs that are real duplicates | >85% | Operator trust |
| **Score Consistency** | Std dev across repeated runs | <0.05 | Deterministic decisions |
| **E2E Latency** | Time from invoice pair to recommendation | <60s | Operator experience |
| **Cost per pair** | Bedrock cost for one Phase 2 analysis | Model-dependent | Budget control |

---

## Dependencies

Core evals require only the project's existing dependencies:

- `psycopg2` — Aurora DB access
- `boto3` — Bedrock API calls

Optional (for visual report and notebook):

```bash
uv add matplotlib --dev   # HTML report charts
uv add jupyter --dev      # Interactive notebook
```
