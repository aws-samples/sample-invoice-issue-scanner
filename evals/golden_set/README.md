<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Golden Set — Labeling Guide

## What Is This?

The golden set is hand-labeled invoice pairs with known ground truth. It's the foundation
of all evaluations — without accurate labels, metrics are meaningless.

## Schema (`labeled_pairs.json`)

```json
{
  "invoice_id_1": "INV-001",
  "invoice_id_2": "INV-002",
  "label": "duplicate | legitimate | ambiguous",
  "confidence": "high | medium",
  "reason": "Why this pair is labeled this way (human rationale)",
  "category": "same_work_different_wording | same_equipment_different_service | ...",
  "expected_phase1_pass": true,
  "expected_phase2_score_range": [0.85, 1.0],
  "expected_recommendation": "FLAG_FOR_REVIEW | DISMISS | NEEDS_CLARIFICATION"
}
```

## Labels

| Label | Definition | Example |
|-------|-----------|---------|
| `duplicate` | Same work billed twice (regardless of wording differences) | Two invoices for "replaced gas valve on RTU 5" 2 days apart |
| `legitimate` | Similar work that is genuinely distinct | Same vendor/site but one is quarterly PM, other is emergency repair |
| `ambiguous` | Domain expert needed — could go either way | Same equipment, overlapping dates, unclear if continuation or re-bill |

## Categories (for stratified metrics)

| Category | Label | What It Tests |
|----------|-------|--------------|
| `same_work_different_wording` | duplicate | Embedding robustness — same job, different description |
| `resubmission_abbreviated` | duplicate | Re-submitted invoice with shortened text |
| `warranty_repeat_same_part` | duplicate | Same part replaced under warranty — economically a duplicate |
| `continuation_vs_duplicate` | legitimate | Hardest case — return visit for related issue vs re-billing |
| `same_vendor_different_equipment` | legitimate | Same vendor/site but work on different assets |
| `different_vendor_different_site` | legitimate | Different vendor AND site — should never match |
| `same_equipment_different_repair` | legitimate | Same asset, clearly different repair type |
| `related_but_separate_repairs` | legitimate | Related symptoms but distinct root causes |
| `similar_repair_different_unit` | ambiguous | Same type of repair but on different equipment unit |
| `legitimate_repeat_same_repair` | legitimate | Same repair legitimately repeated (e.g., scheduled PM) |
| `same_unit_different_component` | ambiguous | Same unit but different component serviced |

## How to Add Pairs

1. Identify pairs from your real invoice data where you **know** the answer
2. Get confirmation from an invoice approver (domain expert)
3. Add to `labeled_pairs.json` following the schema
4. Run `uv run python evals/scripts/eval_phase1_recall.py` to verify pairs exist in DB
5. Commit and track metrics over time

## Minimum Golden Set Size

| Stage | Minimum | Recommended |
|-------|---------|-------------|
| Initial (PoC) | 15-20 pairs | Enough to validate thresholds |
| Production pilot | 50+ pairs | Statistically meaningful metrics |
| Steady state | 100+ pairs | Stratified by category |

## Tips

- Include at least 3-5 pairs in the "ambiguous" category — these reveal where your thresholds struggle
- Balance the set: ~40% duplicates, ~40% legitimate, ~20% ambiguous
- Update labels if your team's judgment changes — the golden set is a living document
- Never use pairs where the label is uncertain — ambiguous is fine, guessing is not
