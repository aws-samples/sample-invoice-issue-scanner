<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Evaluation Framework — Presenter Talk Track

Use this script to introduce the eval framework to the customer's team during the EBA.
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
> Cosine score of [X]. That's above our 0.50 threshold, so Phase 1 catches it. Good."
>
> "And CUSTOM-001 vs CUSTOM-002 — same cooler, but different repairs (fan motor vs
> expansion valve). Cosine score of [X]. It passes too — which is correct, because
> Phase 2 will sort out whether it's a real duplicate or a return visit."

### Cell 4: Threshold Sweep

> "Now — is 0.50 the RIGHT threshold for your data? Let's sweep."

Run the cell. Walk through the output.

> "At 0.50, we get 100% recall and [X]% filter ratio. But look — we could raise it
> to [optimal] and still catch everything, while filtering [Y]% more pairs.
> That's [Y]% fewer Claude calls — direct cost savings."
>
> "YOUR optimal threshold will depend on YOUR invoice descriptions. Some vendors
> write the same work very differently — those need a lower threshold."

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
> uv run python evals/eval_visual_report.py --run-all --open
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

## If Asked: "What about ongoing monitoring?"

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

## If Asked: "Why not just test in production?"

> "Production testing tells you 'something went wrong' after the fact.
> Evals tell you 'the system will get this wrong' before you deploy.
>
> Think of it like this: the golden set is your regression suite.
> Change a threshold? Change a model? Change the prompt? Run the evals.
> If metrics drop, you know before any invoice gets misclassified."

---

## If Asked: "How many pairs do we need?"

> "Phase-based approach:"
>
> | Phase | Pairs | Purpose |
> |-------|-------|---------|
> | EBA (today) | 15-20 | Validate the pipeline works on your data |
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

## Quick Reference — Commands to Show

```bash
# Phase 1 (free, SQL only)
uv run python evals/eval_phase1_recall.py
uv run python evals/eval_threshold_sweep.py

# Phase 2 (Bedrock calls, ~$0.02/pair)
uv run python evals/eval_phase2_accuracy.py

# Model comparison (the cost lever)
uv run python evals/eval_model_compare.py --models haiku,sonnet

# Full exec report with charts
uv run python evals/eval_visual_report.py --run-all --open
```
