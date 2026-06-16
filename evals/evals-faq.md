<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Evaluation FAQ — Tuning, Consistency & Model Selection

## Cost/Quality Levers at a Glance

The duplicate detection pipeline has five tuning levers. Each affects cost, accuracy,
or both. This table summarizes what they do, where to change them, and the tradeoff.

| Lever | What It Controls | Where to Change | Raise It | Lower It | Guiding Principle |
|-------|-----------------|-----------------|----------|----------|-------------------|
| **Phase 1 Cosine Threshold** | Which pairs reach the LLM (pre-filter) | `pipeline_config.json` → `pass1_cosine` | Fewer LLM calls (saves $0.02/pair) but risks missing duplicates | More LLM calls (costs more) but catches all duplicates | Set to highest value where recall = 100%. Never sacrifice recall — a missed duplicate costs $1,000–$5,000+, an LLM call costs $0.02. |
| **Phase 2 AI Score Threshold** | What gets flagged vs routed to human review | `pipeline_config.json` → `pass2_ai_score` | Only high-confidence duplicates get flagged — fewer false alarms but may miss borderline cases | More pairs flagged or sent for human review — catches more but increases analyst workload | Set conservatively (0.85). Let the gray zone (0.50–0.85) go to human review. An analyst spending 2 minutes beats paying a $2,000 invoice twice. |
| **Model Choice** | Quality and cost of Phase 2 analysis | `pipeline_config.json` → `llm_model_id` | Upgrade (Sonnet → Opus): better reasoning on edge cases, ~2x cost | Downgrade (Sonnet → Haiku): cheaper per pair, same accuracy on clear-cut cases | Run the model comparison eval on YOUR data. If cheaper model gets same recall, use it. Bedrock lets you switch models with zero code changes. |
| **Golden Set Size** | Confidence in your metrics | `golden_set/labeled_pairs.json` | More pairs = statistically significant metrics, catches edge cases | Fewer pairs = faster iteration but metrics may not generalize | Start with 15-20 pairs (PoC), grow to 50+ (pilot), 100+ (production). Every operator disagreement becomes a new golden set entry. |
| **Scoring Approach** | How deterministic Phase 2 scores are | Phase 2 prompt + scoring logic | Rubric/extraction (deterministic, explainable) | Holistic prompt (flexible, can catch surprises) | Evolve from holistic (PoC) → rubric (pilot) → extraction + rules (production). Each step trades flexibility for consistency. |

**The economics in one sentence:** The cheapest model that achieves 100% recall on your
data is the right model — and every duplicate invoice caught pays for thousands of LLM calls.

---

## The Problem: LLM Scores Are Non-Deterministic

Phase 2 of the duplicate detection pipeline asks Claude to score invoice pairs on a 0-1
similarity scale. This score determines whether a pair gets flagged for human review.

**The fundamental issue:** Run the same pair through the same prompt twice and you will get
a different score. A pair that scored 0.62 on Monday might score 0.58 or 0.68 on Tuesday.
This is inherent to how large language models generate output — even at low temperature,
token sampling introduces variance.

**Why this matters for production:**

| Scenario | Risk |
|----------|------|
| Pair scores 0.84 on run 1, 0.86 on run 2 | Crosses the 0.85 threshold on one run but not the other — non-deterministic flagging |
| Pair scores 0.62 consistently | Stable, but is 0.62 "the right answer"? No ground truth for the number itself |
| Same pair, different days | Operators see inconsistent behavior — erodes trust |

The variance doesn't matter for clear-cut cases (true duplicates scoring 0.96 won't drift
to 0.80). It matters most for **borderline pairs sitting near the threshold** — which are
precisely the cases where consistency matters most.

---

## The Core Insight: Numeric Problems vs Classification Problems

LLMs are significantly more consistent at **classification** (assigning a label from a
fixed set) than at **regression** (producing a continuous numeric score).

Ask "is this the same vendor? yes/no" — you'll get the same answer 99% of the time.
Ask "how similar are these invoices on a scale of 0 to 1?" — you'll get variance every run.

This is because:

- Classification maps to a small discrete output space (yes/no, A/B/C) — fewer valid tokens
- Numeric scoring requires the model to invent a calibration scale from scratch each time
- The model has no stable internal "ruler" for similarity — it's estimating, not measuring

**The production strategy is therefore:** decompose the holistic numeric question into
multiple classification questions, then compute the score deterministically from the answers.
The LLM does what it's best at (understanding language, assigning labels). Your code does
what it's best at (consistent arithmetic).

---

## Five Approaches to Tighten Consistency

### Approach 1: Rubric Decomposition

Instead of asking "how similar are these on a 0-1 scale?", break the judgment into
discrete, observable criteria and score each independently.

**Example rubric for invoice duplicate detection:**

> Note: Vendor and site are already pre-filtered upstream — pairs only reach Phase 2
> if they share the same vendor AND site. The rubric focuses on what differentiates
> invoices *within* a vendor+site group.

| Criterion | Question | Score | Who Answers |
|-----------|----------|-------|-------------|
| Equipment match | Same asset/unit (e.g., RTU #5, Walk-in Cooler #3)? | 0 or 1 | LLM (text classification) |
| Work scope overlap | Same repair/service described? | 0, 0.5, or 1 | LLM (text classification) |
| Amount proximity | Invoice totals within 10% of each other? | 0 or 1 | **Your code** (pre-computed from structured fields) |
| Date proximity | Service dates within 14 days? | 0, 0.5, or 1 | **Your code** (pre-computed from structured fields) |
| Work order linkage | Same WO number referenced? | 0 or 1 | LLM (text extraction) |
| Part/component match | Same parts listed (model numbers, descriptions)? | 0 or 1 | LLM (text classification) |
| Contextual signals | Warranty/return visit/different root cause? | -0.5, 0, or +0.5 | LLM (text classification) |

> **Important:** Amount and date proximity should NOT be computed by the LLM.
> These are numeric comparisons that your code can do deterministically from
> structured invoice fields (amount, service_date) before the LLM is even called.
> Only send the LLM questions that require *reading comprehension* of free-text
> descriptions — never arithmetic.

**Why it improves consistency:**

- Each sub-question is objective and narrow — the model answers "is this the same vendor?"
  not "how similar does this feel?"
- Variance on binary questions is near-zero
- The final score becomes a deterministic formula over the rubric answers
- Explainability for free — you can show which criteria triggered the flag

**Tradeoff:** You lose the model's ability to spot unexpected similarity signals you
didn't encode in the rubric. A hybrid approach works: rubric for the base score, plus
one "anything else suspicious?" open field.

---

### Approach 2: Deterministic Feature Extraction + Rule-Based Scoring

Use the LLM purely as a **structured extractor**, not a scorer. Ask it to output facts,
then compute the score in your own code:

```text
Context: Pair already pre-filtered to same vendor + same site.

LLM extracts:
  equipment_id: "RTU #5"
  equipment_match: true
  work_type: "gas valve replacement"
  work_scope_overlap: "identical"
  amount_diff_pct: 0%
  days_apart: 14
  same_work_order: true
  parts_match: ["Honeywell VR8205A"]
  is_warranty_context: true

Your code computes:
  score = weights.equipment * equip_match + weights.scope * scope_match + ...
```

**Why this is powerful:**

- The LLM does what it's best at (reading messy text, extracting structured meaning)
- The LLM does NOT do what it's worst at (assigning arbitrary numerical scores)
- Scoring weights become tunable constants — change them without re-running Bedrock
- Consistency is near-100% because the same extracted facts always produce the same score
- Edge cases like warranty repeats become explicit business rules
  (`if warranty_context: apply_discount_factor`) rather than hoping the model figures it out

**This is the recommended production approach.** It separates the AI's job (understanding
language) from the scoring job (applying business rules).

---

### Approach 3: Multi-Model Ensemble (MoE-style)

Run the same pair through 2-3 models, aggregate their outputs.

**The wrong way — averaging scores:**

LLM scores are not calibrated across models. Haiku's 0.7 does not equal Sonnet's 0.7
does not equal Opus's 0.7. They are not on the same scale. Averaging uncalibrated
scores is statistically meaningless.

**The right way — majority vote on classification labels:**

Frame the question as classification, not scoring. Ask each model: "Is this pair a
DUPLICATE, LEGITIMATE, or AMBIGUOUS?" — then take the majority label.

```text
Haiku 4.5:   DUPLICATE
Sonnet 4.6:  DUPLICATE
Opus 4.6:    AMBIGUOUS

Majority (2/3): DUPLICATE -> FLAG_FOR_REVIEW
```

This works because:

- Classification labels are calibration-free — "DUPLICATE" means the same thing
  regardless of which model says it
- No threshold math needed — the output IS the decision
- Disagreement between models is itself a signal (split vote = route to human review)
- Aligns with the core insight: classification is more consistent than numeric scoring

**Limitations:**

- 3x the cost per pair (though you could use 3x Haiku instead of 1x Sonnet — same cost,
  better consistency via vote)
- Latency increases unless calls are parallelized
- A 3-way split (each model picks a different label) still requires a tiebreaker rule

**Verdict:** Viable when framed as classification voting. Particularly interesting as
"3x Haiku with majority vote" vs "1x Sonnet with a score" — similar cost, potentially
better consistency. Worth A/B testing against Approach 1 (rubric) during the pilot phase.

---

### Approach 4: Anchored Few-Shot Calibration

Include 2-3 reference examples in the prompt with known scores, giving the model
fixed calibration points:

```text
(All pairs are same vendor + same site — that's pre-filtered upstream)

Example A (score 0.95): Same gas valve, same WO, same equipment, 2 days apart
Example B (score 0.40): Completely different repair — fan motor vs expansion valve
Example C (score 0.65): Same part replaced, but explicit warranty/recall context

Now score this pair:
```

**Why it helps:** The model no longer invents its own scale — it interpolates between
your anchors. Score consistency improves because the anchors act as fixed reference points.

**Pairs well with:** Approach 1 (rubric). You give rubric examples alongside the criteria.

**Limitation:** Helps reduce drift but doesn't eliminate it. The model still outputs a
continuous number — the variance is smaller but non-zero.

---

### Approach 5: Self-Consistency with Confidence Gating

Run the same model 3 times on the same pair. If results agree within a statistical
threshold, use the median as the production score. If they diverge beyond that
threshold, **automatically route to human review** instead of trusting any single run.

```text
Run 1: DUPLICATE  (score 0.94)
Run 2: DUPLICATE  (score 0.96)
Run 3: DUPLICATE  (score 0.93)

Spread: 0.03 < 0.10 threshold -> Consistent -> Use median (0.94) -> FLAG_FOR_REVIEW
```

```text
Run 1: NEEDS_CLARIFICATION  (score 0.62)
Run 2: DUPLICATE            (score 0.87)
Run 3: NEEDS_CLARIFICATION  (score 0.68)

Spread: 0.25 > 0.10 threshold -> Inconsistent -> Route to HUMAN REVIEW (don't trust any single run)
```

**Why this works:**

- The model IS telling you something when it can't agree with itself — the pair is
  genuinely ambiguous for that prompt/model combination
- Clear-cut pairs (true duplicates, obvious legitimates) will self-agree on every run
- Borderline pairs will diverge — and those are exactly the ones humans should see
- The spread threshold becomes a tunable confidence gate: tight (0.05) = more human
  review but higher trust; loose (0.15) = less human review but occasional misses

**Characteristics:**

- Cost: 3x per pair
- Benefit: Eliminates outliers AND identifies pairs the model is uncertain about
- The divergence signal itself is valuable — it's a built-in "I don't know" detector

**Combining with classification (Approach 3 style):**

Even better — run 3 times with classification labels instead of scores:

- 3/3 agree on DUPLICATE -> auto-flag, high confidence
- 3/3 agree on LEGITIMATE -> auto-dismiss, high confidence
- 2/1 split or 3-way split -> route to human review

This gives you the self-consistency benefit without relying on numeric score
comparison at all.

**Verdict:** A strong production-ready pattern. Works well as a standalone approach for
the pilot phase, or as a confidence layer on top of Approach 1 (rubric) or Approach 2
(extraction + rules) in production.

---

## How the Approaches Compare

| Approach | Consistency Gain | Cost Impact | Complexity | Best For |
|----------|-----------------|-------------|------------|----------|
| 1. Rubric decomposition | High | Same (1 call) | Low | Pilot — structured improvement |
| 2. Feature extraction + rules | Near-perfect | Same (1 call) | Medium | Production — deterministic scoring |
| 3. Multi-model classification vote | High | 3x (or 3x Haiku ~ 1x Sonnet) | Medium | When model diversity adds signal |
| 4. Anchored few-shot | Moderate | Same (1 call) | Low | Quick improvement to existing prompts |
| 5. Self-consistency + confidence gate | High | 3x | Low | Built-in uncertainty detection — auto-routes ambiguous pairs to humans |

---

## Recommendation: PoC to Production Evolution

| Stage | Approach | How Scoring Works | Consistency Level |
|-------|----------|-------------------|-------------------|
| **PoC (now)** | Holistic prompt + single score | LLM produces a 0-1 score directly | Moderate — variance +/- 0.05 typical |
| **Pilot** | Rubric decomposition (#1) | LLM answers 6-8 binary/ternary criteria, formula produces score | High — each sub-answer is a classification |
| **Production** | Structured extraction + business rules (#2) | LLM extracts facts only, deterministic code scores | Near-perfect — same facts always produce same score |

**The key progression:**

1. PoC validates that the *pipeline architecture* works (Phase 1 filter + Phase 2 judge)
2. Pilot proves that rubric-based scoring gives higher consistency with the same accuracy
3. Production separates extraction from scoring entirely — the LLM becomes a reading
   comprehension engine, not a judge

At each stage, the LLM is asked to do less subjective work and more objective classification.
The scoring logic moves from the prompt (non-deterministic) into your code (deterministic).

---

## Validating Consistency at Each Stage

The [eval_consistency.py](scripts/eval_consistency.py) script measures score stability
regardless of which approach is active:

```bash
# Run each golden set pair 5 times, measure variance
uv run python evals/scripts/eval_consistency.py --runs 5

# Limit to 3 pairs to control cost during iteration
uv run python evals/scripts/eval_consistency.py --runs 5 --limit 3
```

**Metrics to track:**

| Metric | PoC Target | Pilot Target | Production Target |
|--------|-----------|--------------|-------------------|
| Avg std deviation | < 0.05 | < 0.03 | < 0.01 |
| Max score spread | < 0.15 | < 0.08 | < 0.03 |
| Recommendation flip rate | < 15% | < 5% | 0% |

As you move from holistic scoring to rubric to extraction, these numbers should tighten
progressively. If they don't, it means the rubric criteria are still too subjective
and need to be broken into more objective sub-questions.

---

## Bottom Line

The consistency problem is not a model problem — it's a **prompt design problem**.
Asking an LLM "give me a number" is asking it to do something it's structurally bad at.
Asking an LLM "is this the same vendor? is this the same part? is this within 30 days?"
converts the problem into classification — which LLMs do reliably.

The production system should use the LLM as a **reader** (extract structured facts from
messy invoice text) and your code as the **scorer** (apply weighted business rules to
those facts). This gives you determinism, explainability, tunability, and consistency —
without sacrificing the AI's ability to understand natural language descriptions.

Since vendor and site are already pre-filtered upstream (pairs only reach Phase 2 if
they share the same vendor + site), the LLM's extraction task is narrower and more
reliable: it only needs to compare *what work was done* on *which equipment* — not
identify entities from scratch.

---

## How Do You Know the Right Phase 1 Threshold?

**Answer:** It is the lowest cosine threshold where your recall is 100%.

Phase 1 is a pre-filter — its only job is to eliminate pairs that are clearly unrelated
so they never reach the expensive Phase 2 LLM call. The threshold must be set so that
**no true duplicate is ever filtered out**. A duplicate lost at Phase 1 is unrecoverable —
Phase 2 will never see it, and you will pay that invoice twice.

**How to find it:**

1. Label a significant number of invoice pairs from YOUR real data (minimum 15-20 pairs,
   ideally 50+)
2. Run the threshold sweep: `uv run python evals/scripts/eval_threshold_sweep.py`
3. The sweep tests thresholds from 0.30 to 0.80 and reports recall + filter ratio at each point
4. Your optimal threshold = the **highest** value where recall remains at 100%

**For our synthetic sample data**, the sweep locked in at a Phase 1 threshold of **0.50**. This
is the highest point where all 5 known duplicates still pass through to Phase 2. At 0.55,
recall drops to 60% — two duplicates with dissimilar wording (cosine scores 0.527 and 0.549)
get filtered out.

**Your threshold will be different.** It depends entirely on how your vendors describe their
work. If vendors use standardized templates, you can likely raise the threshold (more cost
savings). If vendors write free-form descriptions with varied language, you'll need a lower
threshold to catch duplicates that don't "look" similar at the embedding level.

> The guiding principle: **never sacrifice recall to save on LLM costs**. An LLM call
> costs ~$0.02. A missed duplicate invoice costs $1,000–$5,000+. The math never justifies
> filtering too aggressively.

---

## How Do You Arrive at a Phase 2 Threshold?

**Answer:** It depends on your data — specifically, where the gap between "clearly duplicate"
and "clearly legitimate" falls in your score distribution.

Phase 2 is where Claude analyzes the pair and produces a similarity score. The threshold
determines what action is taken:

| Score Zone | Action | What It Means |
|-----------|--------|---------------|
| Above threshold (e.g., > 0.85) | FLAG FOR REVIEW | High confidence duplicate — flag for analyst |
| Middle gray area (e.g., 0.50–0.85) | NEEDS CLARIFICATION | Model is uncertain — route to human review |
| Below lower bound (e.g., < 0.50) | DISMISS | Clearly not a duplicate — no action needed |

**The conservative approach (recommended):** Set the threshold so that borderline pairs
land in the NEEDS CLARIFICATION zone and get reviewed by an analyst. Yes, this means
more human review work — but the alternative is opting out of reviewing a pair that might
be a real duplicate, leaving money on the table.

**For our synthetic sample data**, we observed:

- True duplicates score 0.96–0.97 (well above any reasonable threshold)
- Legitimate pairs score 0.38–0.52 (well below)
- The warranty/recall edge case scored 0.62 (in the gray zone)

With a threshold of 0.85, the clear duplicates get auto-flagged and the gray-zone pair
goes to human review. This is the right tradeoff: the analyst spends 2 minutes reviewing
an uncertain case rather than the company potentially paying a $2,000 invoice twice.

**The art of threshold selection:**

Evaluations are inherently a mix of art and science. The science part is the threshold
sweep, the score distribution, the precision/recall metrics. The art part is deciding
what matters to YOUR business:

- **If false negatives are expensive** (missed duplicates = paying twice) → lower the
  threshold, accept more human review work
- **If false positives are expensive** (flagging legitimate invoices = delayed vendor
  payments, strained relationships) → raise the threshold, accept some misses
- **If human review capacity is limited** → find the narrowest gray zone that captures
  only the truly ambiguous cases

> Net-net: weigh what's important to you based on your data. The eval framework gives
> you the numbers. The threshold decision is yours — it encodes your organization's
> risk tolerance, not a universal truth.

---

## How Do I Pick the Right Model for My Use Case?

**Answer:** Run the same labeled pairs through multiple models and compare accuracy, latency,
and cost. The model comparison eval does this for you — and because you're on AWS Bedrock,
you have access to models from multiple providers through a single API.

### What's available on Bedrock

This isn't limited to Claude. Bedrock gives you a choice across providers and families:

| Provider | Model Family | Relative Cost | Characteristics |
|----------|-------------|---------------|-----------------|
| Anthropic | Claude Haiku 4.5 | 1x (baseline) | Fast, cheap, good for clear-cut cases |
| Anthropic | Claude Sonnet 4.6 | ~3x | Balanced — current default |
| Anthropic | Claude Opus 4.6 | ~5x | Highest reasoning quality |
| Amazon | Nova Micro / Lite / Pro | 0.5x–2x | AWS-native, low latency |
| Meta | Llama 3.x (8B / 70B / 405B) | Varies | Open-weight, good for high-volume |
| Mistral | Mistral Large / Small | 1x–3x | Strong on structured extraction |

> Check current pricing and available models: `aws bedrock list-foundation-models`
> or visit aws.amazon.com/bedrock/pricing. Model availability and pricing change frequently.

### Where to change the model

**For the production pipeline** — one place:

```text
pipeline/pipeline_config.json
  └── models.llm_model_id: "us.anthropic.claude-sonnet-4-6"
```

Change this value to any Bedrock model ID. The pipeline uses the Bedrock `Converse` API,
which is provider-agnostic — same API call works for Claude, Nova, Llama, and Mistral.

**For the model comparison eval** — the catalog in `evals/scripts/eval_model_compare.py`:

```python
MODEL_CATALOG = {
    "haiku": {
        "model_id": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
        "display_name": "Claude Haiku 4.5",
        "tier": "fast/cheap",
    },
    "sonnet": {
        "model_id": "us.anthropic.claude-sonnet-4-6-20260515-v1:0",
        "display_name": "Claude Sonnet 4.6",
        "tier": "balanced",
    },
    # Add any Bedrock model here:
    "nova-pro": {
        "model_id": "us.amazon.nova-pro-v1:0",
        "display_name": "Amazon Nova Pro",
        "tier": "aws-native",
    },
    "llama-70b": {
        "model_id": "us.meta.llama3-70b-instruct-v1:0",
        "display_name": "Llama 3 70B",
        "tier": "open-weight",
    },
}
```

### How to run the comparison

```bash
# Compare default models (haiku, sonnet, opus)
uv run python evals/scripts/eval_model_compare.py

# Compare specific models
uv run python evals/scripts/eval_model_compare.py --models haiku,sonnet,nova-pro

# Limit pairs to control cost during experimentation
uv run python evals/scripts/eval_model_compare.py --models haiku,sonnet --limit 5
```

### What to look at in the results

The comparison produces a side-by-side report. The metrics that matter:

| Metric | What It Tells You | Decision Rule |
|--------|-------------------|---------------|
| **Recall** | Does this model catch all duplicates? | Must be >=95%. If not, eliminate the model regardless of cost. |
| **Precision** | Does it flag legitimate pairs incorrectly? | Must be >=85%. Low precision = alert fatigue for operators. |
| **Cost per pair** | How much does each Phase 2 analysis cost? | Lower is better — but ONLY after recall/precision pass. |
| **Latency** | How fast does it respond? | Must be <60s for interactive use. Batch processing can tolerate more. |
| **Score calibration** | Are scores landing in expected ranges? | Poor calibration = harder to set stable thresholds. |

### The decision framework

```text
Step 1: Eliminate models where recall < 95%
        (doesn't matter how cheap it is if it misses duplicates)

Step 2: Of remaining models, eliminate where precision < 85%
        (flagging legitimate invoices erodes operator trust)

Step 3: Of remaining models, pick the cheapest one
        (if accuracy is equal, why pay more?)

Step 4: If tied on cost, pick the fastest
        (better operator experience)
```

### Example outcome

```text
Model           Recall   Precision   Cost/Pair   Latency
─────────────────────────────────────────────────────────
Haiku 4.5       100%     100%        $0.004      2.1s     ← Winner (if accuracy holds)
Sonnet 4.6      100%     100%        $0.018      9.8s
Opus 4.6        100%     100%        $0.032      14.2s
Llama 3 70B     80%      90%         $0.006      1.8s     ← Eliminated (recall < 95%)
```

In this example, Haiku delivers the same accuracy as Sonnet at 1/4 the cost and 5x
faster. The decision is clear — switch to Haiku and save ~$0.014 per pair. At 500
invoice pairs/month, that's $84/year saved with zero accuracy loss.

### The Bedrock advantage

The key insight: because you're on AWS Bedrock, model selection is a **configuration
change, not a code change**. The `Converse` API abstracts away provider differences.
You can:

- Start with Sonnet (safe default, good reasoning)
- Run the model comparison against your labeled data
- Switch to Haiku if it performs equally (most common outcome for clear-cut domains)
- Try Nova or Llama if cost sensitivity is extreme
- Fall back to Opus only for the hardest edge cases (or use a tiered approach)

You're not locked into one provider's model family. Test what works best for YOUR
invoices at YOUR price/performance sweet spot — the eval framework makes this a
data-driven decision, not a guess.

> Net-net: the model is a tuning lever just like the thresholds. Run the comparison
> on your data, look at recall first (non-negotiable), then optimize for cost.
> Bedrock gives you the flexibility to pick the best price/performance for your
> specific use case across multiple providers — all through one API.
