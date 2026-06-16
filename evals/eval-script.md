<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Evaluation Framework — Presenter Talk Track

Use this script to introduce the eval framework to the customer's team during the PoC.
Estimated time: 20-30 minutes for the walkthrough, then hands-on.

---

## Opening (2 min)

> "Before we start building, I want to show you something that will be critical once you go
> to production — how do you _know_ this system is working correctly?"
>
> "The AI similarity pipeline makes cost-impacting decisions. If it flags an invoice as
> duplicate, a vendor doesn't get paid. If it misses a duplicate, you're paying twice.
> So we need quantitative proof — not just 'it seems to work.'"
>
> "I've built an evaluation framework that lets you measure accuracy, tune the system,
> and make data-driven decisions about cost. Let me walk you through it."

---

## The Three Levers (5 min)

Draw this on a whiteboard or show the pipeline diagram:

```text
Invoice → [Phase 1: Embedding Similarity] → [Phase 2: Claude Analysis] → Recommendation
              ↑ Lever 1                         ↑ Lever 2 & 3
              Cosine threshold                  AI score threshold + Model choice
```

**Lever 1 — Phase 1 Cosine Threshold**

> "This is your pre-filter. It uses vector math — basically free, no LLM calls.
> It asks: 'are these two invoices even in the same ballpark?'"
>
> "Set it too high, you miss duplicates that are worded differently. Set it too low,
> everything passes through and you're paying for Claude calls you don't need."
>
> "Currently at 0.50. We'll use the eval framework to find the right number for YOUR data."

**Lever 2 — Phase 2 AI Score Threshold**

> "This controls what appears on the operator's dashboard. Claude scores every pair —
> this threshold decides what gets flagged for human review."
>
> "Too low = alert fatigue. Too high = missed duplicates."
>
> "Currently at 0.85. No cost impact — it only affects the dashboard, not how many
> Claude calls happen."

**Lever 3 — The Model (the biggest cost lever)**

> "This is where the real money decision is. Claude comes in three tiers:"
>
> | Model | Relative Cost | Best For |
> |-------|---------------|----------|
> | Haiku 4.5 | 1x (cheapest) | Clear-cut pairs, high volume |
> | Sonnet 4.6 | ~3x | Default safe choice |
> | Opus 4.6 | ~5x | Hardest edge cases only |
>
> "Check current per-token rates at aws.amazon.com/bedrock/pricing — LLM pricing
> changes frequently, so always verify before quoting numbers to your leadership."
>
> "The eval framework lets you run the same invoice pairs through all three models and
> compare. If Haiku gets 100% recall on your data — why pay 5x more for Sonnet?"
>
> "This isn't a guess. You'll see the numbers."

---

## Live Demo — The Eval Workflow (10 min)

Open the notebook (`eval_interactive.ipynb`) and run through it together.

### Cell 1: Setup

> "This connects to your Aurora database and loads the pipeline config.
> You can see the current thresholds here."

Run the cell. Point at the printed thresholds.

### Cell 2: Golden Set

> "This is the ground truth — invoice pairs where we KNOW the answer.
> Right now it has synthetic data. After this session, you'll replace
> these with pairs from your real invoices."

Run the cell. Show the label distribution.

> "You want about 40% duplicates, 40% legitimate, 20% ambiguous.
> The ambiguous ones are the most valuable — they show where the system struggles."

### Cell 3: Phase 1 Scores

> "Let's see what cosine similarity scores our pairs get."

Run the cell. Point at the results table.

> "See this? CUSTOM-003 vs CUSTOM-004 — same gas valve replacement, different wording.
> Cosine score of 0.527. That's above our 0.50 threshold, so Phase 1 catches it. Good."
>
> "And CUSTOM-001 vs CUSTOM-002 — same cooler, but different repairs (fan motor vs
> expansion valve). Cosine score of 0.659. It passes too — which is correct, because
> Phase 2 will sort out whether it's a real duplicate or a return visit."

### Cell 4: Threshold Sweep

> "Now — is 0.50 the RIGHT threshold for your data? Let's sweep."

Run the cell. Walk through the output.

> "At 0.50, we get 100% recall and 21% filter ratio. That's our optimal point —
> raising it any further drops recall below 100% because some duplicate pairs
> have low cosine scores (e.g., CUSTOM-003 vs CUSTOM-004 is only 0.527)."
>
> "YOUR optimal threshold will depend on YOUR invoice descriptions. Some vendors
> write the same work very differently — those need a lower threshold. Others use
> templates — those let you raise the threshold and save more on Claude calls."

### Cell 5: Phase 2 + Model Comparison (if time)

> "Let's see how different models handle these pairs."

Run the cell (this makes live Bedrock calls — takes 30-60 seconds).

> "Look at the comparison. If Haiku gets the same recall as Sonnet on your data,
> that's a 5-10x cost reduction you can take to production. The eval framework
> gives you the data to make that call confidently."

---

## Handoff to the Customer (5 min)

> "Here's what I need from your team to make this real:"
>
> **Action item 1: Label 15-20 pairs from your real invoice data.**
>
> "Open `golden_set/labeled_pairs.json`. For each pair, tell me:
> - Is it a duplicate, legitimate, or ambiguous?
> - Why? (one sentence)
> - What do you expect the system to do with it?"
>
> "The best pairs to pick:
> - Duplicates your team caught manually in the past
> - Invoices that looked like dupes but turned out to be different work
> - Cases where you debated or called the vendor"
>
> **Action item 2: Run the eval suite on your data.**
>
> "Once your pairs are labeled, run this one command:"
>
> ```bash
> uv run python evals/scripts/eval_visual_report.py --run-all --open
> ```
>
> "That gives you the full HTML report with charts. Share it with your
> leadership — it shows exactly how accurate the system is on your data."
>
> **Action item 3: Make the model decision.**
>
> "Run the model comparison on your labeled pairs. If Haiku works,
> update `pipeline_config.json` and you're saving 5-10x on every
> invoice processed."

---

## Transition to Hands-On

> "Let's do this now. Who on your team knows the invoice data best?
> Let's pull up 10 pairs together and label them."

Switch from presenting to pair-programming. Help them:

1. Query their DB for recent invoice pairs (same vendor, same site, close dates)
2. Pick pairs where they know the answer
3. Add them to `labeled_pairs.json`
4. Run `eval_phase1_recall.py` to verify they exist in the DB

---

## What About Ongoing Monitoring?

> "Great question. Once you have a golden set, you can:
>
> 1. Run evals on a schedule (weekly or after prompt changes)
> 2. Track metrics over time — are they improving or degrading?
> 3. Expand the golden set as your team catches new edge cases
>
> Every time an operator disagrees with the system's recommendation —
> that's a new golden set entry. The eval framework turns operator
> feedback into measurable improvement."

---

## Why Not Just Test in Production?

> "Production testing tells you 'something went wrong' after the fact.
> Evals tell you 'the system will get this wrong' before you deploy.
>
> Think of it like this: the golden set is your regression suite.
> Change a threshold? Change a model? Change the prompt? Run the evals.
> If metrics drop, you know before any invoice gets misclassified."

---

## How Many Pairs Do We Need?

> "Phase-based approach:"
>
> | Phase | Pairs | Purpose |
> |-------|-------|---------|
> | PoC (today) | 15-20 | Validate the pipeline works on your data |
> | Pilot (next month) | 50+ | Statistically meaningful metrics |
> | Production | 100+ | Full coverage of edge cases by category |
>
> "Start with 15-20. You'll naturally accumulate more as operators
> use the system and flag disagreements."

---

## Closing

> "To summarize — you have three knobs to tune, and a framework that tells
> you exactly how each knob affects accuracy and cost. No guessing.
>
> The homework before our next sync: label 15-20 pairs. That's the one
> thing that only your domain experts can do. Everything else — the eval
> scripts, the reports, the charts — is built and ready."

---

## Reading the Evaluation Report (10 min)

After running `uv run python evals/scripts/eval_visual_report.py --run-all --open`, walk the customer
through each section of the HTML report. Here's what each section means and what to look for.

---

### Section 1: Current Configuration

> "This is a snapshot of the three levers at the time the eval ran."

| Field | Current Value | What It Means |
|-------|---------------|---------------|
| Phase 1 Threshold | 0.50 | Cosine cutoff — pairs below this never reach Claude |
| Phase 2 Threshold | 0.85 | AI score cutoff — pairs above this get flagged for human review |
| LLM Model | Claude Sonnet 4.6 | The model making Phase 2 judgment calls |
| Golden Set Size | 14 pairs | How many labeled pairs were tested |

> "If you change any of these settings in `pipeline_config.json` and re-run the eval,
> the numbers in the report will update. This is how you iterate toward the right config."

---

### Section 2: Key Metrics (the Gauges)

> "These are the four numbers that matter most."

| Metric | Result | Target | What It Means |
|--------|--------|--------|---------------|
| **Recall** | 80% | >95% | Of the known duplicates, how many did the system catch? 80% means 1 in 5 duplicates slipped through. |
| **Precision** | 100% | >85% | Of the pairs flagged, how many were actually duplicates? 100% means zero false alarms. |
| **Avg Latency** | 9.8s | <60s | How long each pair takes end-to-end. Under 10s is excellent. |
| **Filter Ratio** | 21% | 70-90% | How many pairs Phase 1 eliminates before Claude. Low = paying for more LLM calls than needed. |

> "The gauges use traffic-light coloring:
>
> - **Green** = meets target
> - **Yellow** = worth reviewing
> - **Red** = action needed
>
> In our case: recall is yellow/red because we're at 80% instead of 95%. But precision is perfect green."

**What to tell the customer:**

> "100% precision is great — when this system says 'duplicate', it's right every time.
> The 80% recall means one pair slipped through. Let's look at WHY to decide if it's
> a system problem or an edge case we're comfortable with."

---

### Section 3: Pipeline Performance (Stats Grid)

> "This is the throughput view — how much work the pipeline did."

| Stat | Value | Meaning |
|------|-------|---------|
| Pairs Tested | 14 | Total golden set pairs processed |
| Filtered at Phase 1 | 21% (3 pairs) | These never hit Bedrock — free filtering |
| Phase 2 LLM Calls | 11 | Pairs that required Claude analysis |
| Avg Latency/Pair | 9.8s | Includes both filtered (instant) and analyzed pairs |

> "In production with 500 invoices/month, the filter ratio directly translates to cost.
> If Phase 1 filters 80% of pairs, you're paying for Claude on only 20%.
> Right now we're at 21% filter — which means almost everything goes to Phase 2.
> We'll tune that with the threshold sweep."

---

### Section 4: Threshold Analysis (Sweep Chart)

> "This chart answers: 'What's the best Phase 1 threshold for our data?'"

**How to read it:**

- **Blue line (Recall)** — must stay at 100%. Any dip = missed duplicates that can never be recovered
- **Green line (Filter %)** — higher is better (more pairs filtered = lower cost)
- **Optimal point** — the rightmost threshold where blue is still at 100%

> "In our golden set, optimal is 0.50 — we can't raise it without losing recall.
> This is because some of our duplicate pairs use very different wording (e.g., CUSTOM-003
> vs CUSTOM-004 has a cosine of only 0.527). With more labeled data from YOUR invoices,
> this optimal point will shift — probably higher, which means more cost savings."

**Action item for the customer:**

> "Once you add your real invoice pairs, re-run this sweep. If your data shows the threshold
> can be raised to 0.60 or 0.65, that's free cost savings — more pairs get filtered without
> any accuracy loss."

---

### Section 5: Score Distribution (Scatter Plot)

> "This shows where each pair lands on the AI score scale."

**How to read it:**

- **Red dots** = true duplicates (should be to the RIGHT of the threshold line)
- **Green dots** = legitimate pairs (should be to the LEFT)
- **Yellow dots** = ambiguous pairs (can be either side)
- **Vertical dashed line** = the Phase 2 threshold (0.85)

**Ideal pattern:**

> "You want a clean separation — red clustered above 0.85, green clustered below 0.50.
> The gap in the middle is your safety margin. The wider that gap, the more confident
> you can be in the system's decisions."

**What overlap means:**

> "If you see red and green dots in the same zone (say 0.60-0.80), those are the
> hard cases. The system is uncertain. That's where the `NEEDS_CLARIFICATION`
> recommendation comes from — it's saying 'a human should look at this one.'"

In our results:

- 4 duplicates scored 0.96-0.97 (clearly above threshold — strong catches)
- 1 duplicate scored 0.62 (warranty/recall case — below threshold, the miss)
- Legitimate pairs scored 0.38-0.52 (clearly below — no false positives)
- Ambiguous pair scored 0.72 (correctly in the uncertain zone)

---

### Section 6: Recommendations & Next Steps

> "The report generates prioritized action items based on what it found."

**Current recommendations from our eval run:**

| Priority | Finding | Action |
|----------|---------|--------|
| **Medium** | Filter ratio is only 21% — most pairs still reach Phase 2 | Consider raising `pass1_cosine` if recall remains at 100% |
| **High** | Recall is 80% — below 95% target | Review missed pairs. Consider lowering `pass2_ai_score` or upgrading model |

> "The 'review missed pairs' recommendation is key. Let's look at what was missed."

**Walking through the missed pair:**

> "CUSTOM-003 vs CUSTOM-010 — same gas valve, same RTU, same vendor, 6 weeks apart.
> But CUSTOM-010 explicitly says 'the previous valve failed prematurely — warranty replacement.'
> Claude scored it 0.62 and said `NEEDS_CLARIFICATION`."
>
> "Is that wrong? Actually, no. This IS ambiguous. A warranty repeat is economically
> a duplicate (same part, same cost), but operationally it's a legitimate new work order.
> The system is correctly uncertain."
>
> "Your team decides: should warranty repeats be flagged? If yes, lower the Phase 2
> threshold from 0.85 to 0.60. If no, leave it — and relabel that pair as 'ambiguous'
> in the golden set."

---

### Section 7: Understanding Status Badges

The report header shows an overall status:

| Badge | Meaning | Action |
|-------|---------|--------|
| **ALL PASS** | Every metric meets target | Ready for production use |
| **NEEDS ATTENTION** | Some metrics below target or worth reviewing | Tune thresholds or expand golden set |
| **CRITICAL** | Key metrics (recall/precision) are failing | Do not deploy — investigate root cause |

> "Our report shows 'NEEDS ATTENTION'. That's expected for a first eval run with synthetic data.
> Once you add your real invoice pairs and tune the thresholds, you'll aim for 'ALL PASS'
> before going live."

---

### Interpreting Results for Leadership

When presenting to non-technical stakeholders, translate the metrics:

| Technical Metric | Business Translation |
|------------------|---------------------|
| Recall = 80% | "The system catches 4 out of 5 duplicate invoices automatically" |
| Precision = 100% | "When it flags something, it's right every time — no wasted investigation time" |
| Avg Latency = 9.8s | "Results appear in under 10 seconds per invoice pair" |
| Filter Ratio = 21% | "Phase 1 eliminates 1 in 5 pairs before the expensive AI step runs" |
| Cost per pair = ~$0.02 | "Each AI analysis costs about 2 cents" |

> "The bottom line: the system is conservative — it never cries wolf (100% precision),
> but it can miss subtle cases (80% recall). As you add more training examples from your
> real data, recall will improve. The framework gives you the numbers to track that journey."

---

## Quick Reference — Commands to Show

```bash
# Phase 1 (free, SQL only)
uv run python evals/scripts/eval_phase1_recall.py
uv run python evals/scripts/eval_threshold_sweep.py

# Phase 2 (Bedrock calls, ~$0.02/pair)
uv run python evals/scripts/eval_phase2_accuracy.py

# Model comparison (the cost lever)
uv run python evals/scripts/eval_model_compare.py --models haiku,sonnet

# Full exec report with charts
uv run python evals/scripts/eval_visual_report.py --run-all --open
```
