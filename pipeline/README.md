<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Pipeline — AI Similarity Detection (Engine C)

Two-pass duplicate detection pipeline: embedding similarity pre-screening followed by Claude LLM analysis.

## Structure

```
pipeline/
├── pipeline_config.json         # Tunable thresholds and model IDs
├── config.py                    # Config loader (JSON + defaults + Aurora connection)
└── engine_c/
    ├── orchestrator.py          # Batch runner — finds all candidates, runs Pass 2
    ├── pass1_embeddings.py      # pgvector cosine similarity queries
    ├── pass2_analysis.py        # Claude Converse API structured analysis
    └── prompts.py               # System + user prompt templates for Pass 2
```

## Running the pipeline

```bash
uv run python -m pipeline.engine_c.orchestrator
```

This executes:
1. **Pass 1** — pgvector cosine similarity finds candidate pairs (threshold >= 0.50)
2. **Pass 2** — Claude Sonnet 4.6 analyzes surviving pairs with structured JSON output (threshold >= 0.85)
3. Results are written to the `similarity_results` table in Aurora

## Configuration

All tunable parameters are in `pipeline_config.json`:

| Parameter | Default | Description |
|---|---|---|
| `pass1_cosine` | 0.50 | Minimum embedding similarity to become a candidate |
| `pass2_ai_score` | 0.85 | Minimum Claude score to flag for review |
| `lookback_days` | 365 (PoC) / 90 (prod) | How far back to compare invoices |
| `embedding_model_id` | `amazon.titan-embed-text-v2:0` | Amazon Bedrock model for embeddings |
| `llm_model_id` | `us.anthropic.claude-sonnet-4-6-20260515-v1:0` | Amazon Bedrock model for Pass 2 |

## Key design decisions

- Embeddings are computed on `description_cleaned` only (not amounts, dates, etc.)
- Pass 1 threshold is intentionally low (0.50) to catch paraphrased duplicates
- See [ARCHITECTURE-2.md](../docs/engineering/ARCHITECTURE-2.md#design-decisions-faq) for full rationale
