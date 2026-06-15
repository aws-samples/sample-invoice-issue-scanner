<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# IRIS Evaluation Framework

Structured evaluation suite for the two-phase AI similarity detection pipeline.
Use this to validate accuracy, tune thresholds, and pick the right LLM model for your data.

## Why Evaluate?

The IRIS pipeline makes cost-impacting decisions: flag an invoice as duplicate → vendor doesn't get paid.
Without evaluation, you're trusting the system blindly. This framework gives you:

- **Confidence** — quantitative proof the system works on YOUR data
- **Tuning** — data-driven threshold selection instead of guesswork
- **Cost control** — pick the cheapest LLM model that meets your accuracy target
- **Ongoing monitoring** — detect accuracy drift as invoice patterns change

---

## The Three Levers of Control

The IRIS pipeline has three tunable parameters that directly control accuracy, cost, and operator experience:

### Lever 1: Phase 1 Cosine Threshold (`pass1_cosine`)

| Setting | Effect |
|---------|--------|
| **What it does** | Controls how many invoice pairs survive the embedding pre-filter and advance to Phase 2 (Claude) |
| **Current value** | 0.50 |
| **Lower threshold** | More pairs pass → higher recall (catches subtle duplicates) but more LLM calls (higher cost) |
| **Higher threshold** | Fewer pairs pass → lower cost but risk missing paraphrased duplicates |
| **Tune with** | `eval_threshold_sweep.py` — finds the highest threshold that catches 100% of your duplicates |

> **Critical insight**: A duplicate missed at Phase 1 is gone forever — it never reaches Claude.
> Always prioritize 100% recall here, even if it means more Phase 2 calls.

### Lever 2: Phase 2 AI Score Threshold (`pass2_ai_score`)

| Setting | Effect |
|---------|--------|
| **What it does** | Controls what gets flagged for human review after Claude's analysis |
| **Current value** | 0.85 |
| **Lower threshold** | More pairs flagged → more alerts for operators (potential alert fatigue) |
| **Higher threshold** | Fewer alerts → quieter dashboard but risk missing borderline duplicates |
| **Tune with** | `eval_phase2_accuracy.py` — shows precision/recall at your chosen threshold |

> **No cost impact** — this threshold only affects what appears on the dashboard, not how many LLM calls are made.
> Tune based on operator tolerance: how many false alerts per day is acceptable?

### Lever 3: Phase 2 Model Choice (the biggest cost lever)

> **Pricing effective as of June 2026.** Always check [Amazon Bedrock Pricing](https://aws.amazon.com/bedrock/pricing/) for current rates before making cost decisions or quoting to customers. The table below shows relative positioning only — exact dollar amounts are maintained in `eval_model_compare.py` and should be verified against the pricing page before each eval run.

| Model | Relative Cost | Best For |
|-------|---------------|----------|
| **Claude Haiku 4.5** | 1x (cheapest) | High-volume, clear-cut pairs |
| **Claude Sonnet 4.6** | ~3x | Balanced accuracy and cost |
| **Claude Opus 4.6** | ~5x | Hardest edge cases |

| Setting | Effect |
|---------|--------|
| **What it does** | Determines which Claude model performs the pairwise deep comparison |
| **Current value** | Sonnet 4.6 |
| **Cheaper model (Haiku)** | 3-5x cost reduction per pair but may miss subtle paraphrased duplicates |
| **Expensive model (Opus)** | Best reasoning on ambiguous cases but ~5x cost per pair |
| **Tune with** | `eval_model_compare.py` — runs same pairs through all models, compares accuracy |

> **Decision framework**: Start with Haiku. If it catches all your golden-set duplicates, you're done.
> Upgrade to Sonnet only if Haiku misses edge cases. Use Opus only as a fallback for the hardest 5%.

---

## File Structure

```text
evals/
├── golden_set/
│   ├── labeled_pairs.json       # Ground truth: known duplicate/legitimate pairs
│   └── README.md                # Labeling guide and schema documentation
├── eval_phase1_recall.py        # Phase 1: cosine pre-filter recall (free, SQL only)
├── eval_phase2_accuracy.py      # Phase 2: Claude judge precision/recall
├── eval_threshold_sweep.py      # Sweep cosine thresholds to find optimal
├── eval_model_compare.py        # Compare Haiku/Sonnet/Opus accuracy and cost
├── eval_consistency.py          # Score stability across repeated runs
├── eval_end_to_end.py           # Full pipeline precision/recall
├── eval_report.py               # Aggregate all metrics into one summary (text)
├── eval_visual_report.py        # Executive HTML report with charts and recommendations
├── eval_interactive.ipynb       # Interactive notebook for exploration
├── conftest.py                  # Shared fixtures (DB connection, helpers)
├── results/                     # JSON + HTML outputs from each eval run
└── README.md                    # This file
```

---

## Step-by-Step Guide

### Prerequisites

- Aurora PostgreSQL with invoices seeded and embeddings generated
- AWS credentials with Bedrock access (Titan Embeddings + Claude models)
- Python environment: `uv sync` from project root

### Step 1: Label Your Golden Set (15 min)

The golden set is the foundation. Without accurate labels, all metrics are meaningless.

1. Open `golden_set/labeled_pairs.json`
2. Replace the `PLACEHOLDER` entries with real invoice pairs from your data
3. For each pair, provide:
   - `label`: "duplicate", "legitimate", or "ambiguous"
   - `reason`: Why you labeled it this way (human rationale)
   - `category`: What type of pair it is (see categories in `golden_set/README.md`)
   - `expected_phase1_pass`: Should this pair survive the cosine filter?
   - `expected_phase2_score_range`: What AI score range do you expect?
   - `expected_recommendation`: FLAG_FOR_REVIEW, DISMISS, or NEEDS_CLARIFICATION

**Minimum set**: 15-20 pairs. Aim for ~40% duplicates, 40% legitimate, 20% ambiguous.

**Where to find pairs**:

- Duplicates: invoices your team caught manually in the past
- Legitimate: similar-looking invoices that turned out to be different work
- Ambiguous: cases where your team debated or needed vendor clarification

### Step 2: Validate Phase 1 Recall (5 min)

No cost — uses only SQL/pgvector math.

```bash
uv run python evals/eval_phase1_recall.py
```

**What to look for**:

- Recall = 100% → your threshold catches all duplicates (**required**)
- If recall < 100% → lower the Phase 1 threshold (see next step)

### Step 3: Tune the Phase 1 Threshold (5 min)

No cost — SQL only.

```bash
uv run python evals/eval_threshold_sweep.py
```

**What to look for**:

- The highest threshold that achieves 100% recall
- The filter ratio at that threshold (higher = more cost savings)
- Update `pipeline_config.json` → `thresholds.pass1_cosine` with the optimal value

### Step 4: Evaluate Phase 2 Accuracy (2-5 min, ~$0.02/pair)

```bash
# Live Bedrock calls
uv run python evals/eval_phase2_accuracy.py

# Or use cached results from previous pipeline runs
uv run python evals/eval_phase2_accuracy.py --cached
```

**What to look for**:

- Recall > 95% (of true duplicates, Claude flags them)
- Precision > 85% (of flagged pairs, most are real duplicates)
- Any false positives (legitimate invoices incorrectly flagged)

### Step 5: Compare Models (5-10 min, ~$0.02-0.10/pair per model)

This is the biggest cost decision — run the same pairs through different models.

```bash
# Compare Haiku and Sonnet (most common comparison)
uv run python evals/eval_model_compare.py --models haiku,sonnet

# Include Opus for the full picture
uv run python evals/eval_model_compare.py --models haiku,sonnet,opus

# Limit pairs to control cost during exploration
uv run python evals/eval_model_compare.py --models haiku,sonnet --limit 5
```

**What to look for**:

- Can Haiku match Sonnet's recall? If yes → use Haiku (10x cheaper)
- Does Opus catch anything Sonnet misses? If not → Sonnet is sufficient
- Cost per pair across models (reported in the output)

**Decision matrix**:

| Haiku Recall | Sonnet Recall | Recommendation |
|-------------|---------------|----------------|
| = Sonnet | - | Use Haiku (cheapest) |
| < Sonnet but > 95% | ≥ 95% | Use Haiku (good enough) |
| < 95% | ≥ 95% | Use Sonnet (accuracy matters) |
| < 95% | < 95% | Use Opus or tune prompts |

### Step 6: Check Consistency (optional, ~$0.10/pair)

```bash
# Run each pair 5 times to check score stability
uv run python evals/eval_consistency.py --runs 5

# Limit to 3 pairs to save cost
uv run python evals/eval_consistency.py --runs 5 --limit 3
```

**What to look for**:

- Std deviation < 0.05 per pair (at temp 0.1, should be very stable)
- No recommendation "flips" (same pair getting different recommendations)

### Step 7: Run End-to-End Eval (5 min)

Full pipeline: Phase 1 → Phase 2 → recommendation.

```bash
uv run python evals/eval_end_to_end.py
```

**What to look for**:

- E2E Recall > 95%
- E2E Precision > 85%
- Latency per pair < 60s
- Cost savings from Phase 1 filtering

### Step 8: Generate the Report

```bash
# Text report from saved results
uv run python evals/eval_report.py

# Or run everything fresh and report
uv run python evals/eval_report.py --run-all
```

This produces a summary table suitable for CLI review.

### Step 9: Generate the Executive Visual Report

```bash
# Generate HTML report from saved results (requires matplotlib)
uv run python evals/eval_visual_report.py

# Run all evals then generate report
uv run python evals/eval_visual_report.py --run-all

# Generate and open in browser
uv run python evals/eval_visual_report.py --open
```

This produces a **self-contained HTML file** (`evals/results/iris_eval_report.html`) with:

- Donut gauges for key metrics (recall, precision)
- Threshold sweep chart (recall vs cost trade-off)
- Model comparison bar charts (accuracy, cost, latency side-by-side)
- Score distribution scatter plot (duplicates vs legitimate)
- Prioritized recommendations with action items
- Overall pipeline health status badge

The report is designed for executive audiences — no technical setup required to view.
Share the HTML file directly; it has no external dependencies (charts are embedded as images).

---

## Interactive Notebook vs CLI Scripts — When to Use Which

| Approach | When to Use | Best For |
|----------|-------------|----------|
| **CLI scripts** (Steps 2–9) | Running evals independently, CI pipelines, repeatable batch runs | Solo work, automation, generating reports |
| **Notebook** (`eval_interactive.ipynb`) | Live hands-on session, pair-programming, teaching | Working alongside the customer's dev team |

**Use the notebook when:**

- You're sitting with the customer and want to explore interactively
- You want to tweak a threshold and re-run a single cell to see the impact
- You're teaching the eval workflow and want visible, step-by-step output
- The customer wants to experiment with model choices in real time

**Use the CLI scripts when:**

- You want to run a full eval suite in one command
- You're generating the final report for stakeholders
- You want repeatable, documented results saved to `results/`
- You're integrating evals into a CI/CD pipeline

**During the EBA:**

```text
Day 1 afternoon:  Open the notebook together with the customer's devs
                  → Cells 1-3: validate Phase 1, run threshold sweep
                  → Discuss their data distribution, pick optimal threshold

Day 2 morning:    Cells 4-5: Phase 2 accuracy + model comparison
                  → Customer sees Haiku vs Sonnet on their own data
                  → Make the model selection decision together

Day 2 afternoon:  Switch to CLI:
                  → uv run python evals/eval_visual_report.py --run-all --open
                  → Hand the HTML report to business stakeholders
```

The notebook is the **working session** tool. The visual report is the **deliverable** you leave behind.

Launch the notebook:

```bash
uv run jupyter notebook evals/eval_interactive.ipynb
```

---

## Running with Synthetic Data (PoC / Demo Mode)

The eval framework ships with synthetic invoice pairs (CUSTOM-001 through CUSTOM-004) so it runs
end-to-end out of the box — no customer data required.

**To seed the demo data:**

```bash
uv run python db/seed/load_custom_invoices.py
```

This loads the sample invoices into Aurora with embeddings, giving you a working eval pipeline to
demonstrate during the EBA even if the customer's real data isn't ready on Day 1.

**Transition to real data:**

1. Customer labels 15-20 of their own invoice pairs
2. Replace entries in `golden_set/labeled_pairs.json` (keep the same schema)
3. Re-run the same eval scripts — zero code changes needed

The synthetic data serves as:

- A **safety net** if real data isn't prepared in time
- A **teaching tool** to walk through the eval workflow before touching production data
- A **validation** that the pipeline infrastructure works correctly

---

## Applying Your Tuned Settings

After evaluation, update `pipeline/pipeline_config.json`:

```json
{
  "thresholds": {
    "pass1_cosine": 0.55,
    "pass2_ai_score": 0.85,
    "lookback_days": 90
  },
  "models": {
    "embedding_model_id": "amazon.titan-embed-text-v2:0",
    "llm_model_id": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
    "aws_region": "us-west-2"
  }
}
```

Changes take effect immediately — no code changes required.

---

## Cost Estimation

> **Pricing effective as of June 2026.** Always verify current rates at [Amazon Bedrock Pricing](https://aws.amazon.com/bedrock/pricing/) before quoting to customers. For actual dollar amounts, see [PRIVATE/pricing/poc-cost-estimate.md](../PRIVATE/pricing/poc-cost-estimate.md). The estimates below are illustrative — run `eval_model_compare.py` for actual cost-per-pair measurements on your workload.

For a system processing N invoices/month with D% flagged at Phase 1.
Assumes ~2K input tokens + ~1K output tokens per pair (typical for invoice comparison):

| Component | Relative Cost | How to Calculate |
|-----------|---------------|-----------------|
| Phase 1 (pgvector) | Free (SQL math) | No API calls — just vector distance in Aurora |
| Phase 2 (Haiku 4.5) | 1x baseline | `(input_tokens/1M × haiku_input_rate) + (output_tokens/1M × haiku_output_rate)` |
| Phase 2 (Sonnet 4.6) | ~3x Haiku | Same formula with Sonnet rates |
| Phase 2 (Opus 4.6) | ~5x Haiku | Same formula with Opus rates |

Cost/pair formula: `(input_tokens / 1,000,000 × input_price) + (output_tokens / 1,000,000 × output_price)`

Look up current per-model rates at [aws.amazon.com/bedrock/pricing](https://aws.amazon.com/bedrock/pricing/) and plug into the formula above. The `eval_model_compare.py` script does this automatically and reports cost per pair in its output.

Phase 1 filtering is the force multiplier — reducing the pairs that reach Phase 2 directly reduces LLM cost.

---

## Metrics Reference

| Metric | Definition | Target | Why It Matters |
|--------|-----------|--------|----------------|
| **Phase 1 Recall** | % of true duplicates surviving cosine filter | 100% | A miss here is unrecoverable |
| **Phase 1 Filter Ratio** | % of pairs eliminated before Phase 2 | 70-90% | Direct cost savings |
| **Phase 2 Recall** | % of true duplicates Claude flags | >95% | Money at stake |
| **Phase 2 Precision** | % of flagged pairs that are real duplicates | >85% | Operator trust |
| **Score Consistency** | Std dev across repeated runs | <0.05 | Deterministic decisions |
| **E2E Latency** | Time from invoice to recommendation | <60s | Operator experience |
| **Cost per pair** | Bedrock cost for one Phase 2 analysis | Model-dependent | Budget control |

---

## Dependencies

Core evals (Phase 1, Phase 2, model compare) only need the project's existing dependencies:

- `psycopg2` — Aurora DB access
- `boto3` — Bedrock API calls

The visual report (`eval_visual_report.py`) additionally requires:

- `matplotlib` — chart generation

Install with:

```bash
uv add matplotlib --dev
```

The interactive notebook additionally requires:

```bash
uv add jupyter --dev
```
