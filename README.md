<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Invoice Review System — AI-Powered Duplicate Detection

AI-powered invoice review system that detects duplicate billing and semantic similarity in vendor invoices using a two-pass approach: pgvector cosine similarity pre-screening followed by Claude LLM analysis on Amazon Bedrock.

---

## Architecture

```mermaid
flowchart LR
    subgraph UI["React UI"]
        Dashboard["Dashboard"]
        AISimilarity["AI Similarity View"]
    end

    subgraph API["FastAPI Server"]
        Candidates["/candidates"]
        Analysis["/{id1}/{id2}"]
        Clarification["/generate-clarification"]
    end

    subgraph Pipeline["Engine C Pipeline"]
        Pass1["Pass 1: pgvector Cosine"]
        Pass2["Pass 2: Claude Analysis"]
    end

    subgraph AWS["AWS Services"]
        Aurora["Aurora PostgreSQL + pgvector"]
        Bedrock["Amazon Bedrock"]
    end

    Dashboard --> Candidates
    AISimilarity --> Analysis
    AISimilarity --> Clarification

    Candidates --> Pass1
    Analysis --> Pass2
    Clarification --> Bedrock

    Pass1 --> Aurora
    Pass2 --> Bedrock

    style UI fill:#4A6FA5,stroke:#3A5A8A,color:#fff
    style API fill:#5B9279,stroke:#4A7A64,color:#fff
    style Pipeline fill:#7B6B8D,stroke:#5F5570,color:#fff
    style AWS fill:#C17C4E,stroke:#A0663D,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

**Two-Pass Detection:**

1. **Pass 1** — Pre-filter: pgvector cosine similarity finds candidate pairs (threshold >= 0.50). Cost: near-zero (SQL only).
2. **Pass 2** — Claude Sonnet 4.6 analyzes surviving pairs with structured JSON output (threshold >= 0.85). Only runs on candidates that pass the pre-filter.

Result: ~85% cost reduction vs. running LLM on all pairs.

### Where does each component run?

| Component | Runs on | What it does |
|---|---|---|
| React UI + FastAPI | **Your laptop** (localhost) | Thin orchestration layer — UI rendering + API routing |
| Pass 1 (vector cosine) | **Aurora (AWS)** | pgvector math executes inside PostgreSQL |
| Pass 2 (LLM analysis) | **Amazon Bedrock (AWS)** | Claude Sonnet 4.6 structured analysis |
| Embeddings | **Amazon Bedrock (AWS)** | Amazon Titan v2 generates vectors at ingestion |
| Data storage | **Amazon Aurora (AWS)** | PostgreSQL 16 — invoices, embeddings, results |

Your laptop orchestrates. AWS does the heavy lifting. See [ARCHITECTURE-1.md](docs/engineering/ARCHITECTURE-1.md#runtime-component-placement-poc) for the full diagram.

---

## Getting Started

> **Full step-by-step guide:** [docs/engineering/QUICKSTART.md](docs/engineering/QUICKSTART.md)

| Path | AWS Required | Time | Use case |
|---|---|---|---|
| **A. Prototype only** | No | 2 min | Explore the UI, demo the workflows |
| **B. Full system** | Yes | 15 min | Run the live detection pipeline with real Amazon Bedrock + Amazon Aurora |

**Quick start (Path A — no AWS):**

```bash
git clone <repo-url> && cd inv-mgmt
cd prototype/ui && npm install && cd ../api-server && npm install && cd ..
python start_servers.py
# → UI: http://localhost:3000  |  API: http://localhost:8000
```

**Quick start (Path B — with AWS):**

```bash
git clone <repo-url> && cd inv-mgmt
uv sync && cd app/ui && npm install && cd ../..
uv run python deploy/deploy_aurora.py          # Aurora + pgvector (5-8 min)
uv run python deploy/deploy_s3_inbox.py        # S3 inbox + Ingest Lambda
uv run python db/seed/generate_invoices.py     # Synthetic data
uv run python db/seed/embed_and_seed.py        # Embed + seed Aurora
uv run python -m pipeline.engine_c.orchestrator  # Run detection
python app/start_servers.py                    # Start local UI + API
```

For multi-account deployment, production deploy, and teardown — see [QUICKSTART.md](docs/engineering/QUICKSTART.md).

---

## Project Structure

```text
inv-mgmt/
├── app/                         # Production application (FastAPI + React)
│   ├── api-server/              #   FastAPI backend (local + Lambda)
│   │   ├── main.py              #     App entry point + CORS
│   │   ├── db.py                #     Connection pool (Secrets Manager)
│   │   └── routes/              #     API endpoints
│   ├── ui/                      #   React 18 + Vite + Tailwind + TanStack Query
│   │   └── src/
│   │       ├── pages/           #     Dashboard, AISimilarity views
│   │       └── api/             #     Axios client + query hooks
│   └── start_servers.py         #   Local dev launcher (both servers)
│
├── pipeline/                    # AI detection engine
│   ├── config.py                #   Loads thresholds + Aurora config
│   ├── pipeline_config.json     #   Tunable thresholds
│   └── engine_c/                #   Two-pass similarity detection
│       ├── orchestrator.py      #     CLI runner + orchestration
│       ├── pass1_embeddings.py  #     pgvector cosine queries
│       ├── pass2_analysis.py    #     Bedrock Claude analysis
│       └── prompts.py           #     LLM prompt templates
│
├── prototype/                   # Standalone demo UI (no AWS required)
│   ├── ui/                      #   React frontend (static JSON data)
│   ├── data/                    #   Synthetic invoice datasets
│   └── start_servers.py         #   Local launcher
│
├── db/                          # Database schema + seeding
│   ├── schema.sql               #   PostgreSQL + pgvector schema
│   └── seed/                    #   Data generation + embedding scripts
│
├── deploy/                      # Deployment scripts (boto3, no CDK)
│   ├── cloudformation.yaml      #   One-click CloudFormation (full stack)
│   ├── deploy_aurora.py         #   Provision Aurora Serverless v2
│   ├── deploy_lambda_api.py     #   Deploy API to Lambda + API Gateway
│   ├── deploy_frontend.py       #   Deploy UI to S3 + CloudFront
│   ├── deploy_s3_inbox.py       #   S3 inbox + Ingest Lambda + EventBridge
│   ├── promote.py               #   Smart change detection + deploy
│   └── teardown_all.py          #   Full teardown (all resources)
│
├── agent/                       # Strands agent (chat-based invoice queries)
│   ├── main.py                  #   CLI entry point
│   ├── system_prompt.py         #   Agent system prompt
│   └── tools/                   #   @tool functions
│
├── scripts/                     # Utility scripts (data generation, diagrams)
│
└── docs/                        # Documentation (split by audience)
    ├── demo/                    #   Presenter materials
    │   ├── demo-script.md       #     Talk track for customer demos
    │   ├── arch-review-script.md#     Architecture walkthrough
    │   └── architecture-viewpoint.md  # High-level visual overview
    ├── engineering/             #   Developer / handoff materials
    │   ├── QUICKSTART.md        #     Setup, deploy, teardown (single entry point)
    │   ├── OPERATIONS.md        #     AWS resources, runbook, testing
    │   ├── ARCHITECTURE-1.md    #     System architecture diagrams (with AWS PNGs)
    │   ├── ARCHITECTURE-2.md    #     Detection logic, flows, DB schema, design FAQ
    │   └── PRODUCTION.md        #     Production migration + handoff options
    └── agent-tool-itinerary.md  #   Canonical agent tool registry
```

---

## Documentation

### Demo / Presenter

| Document | Purpose |
|---|---|
| [Demo Script](docs/demo/demo-script.md) | 9-act UI walkthrough with talking points |
| [Architecture Review](docs/demo/arch-review-script.md) | Technical architecture walkthrough for stakeholders |
| [Architecture Viewpoint](docs/demo/architecture-viewpoint.md) | Mermaid diagrams: pipeline, two-pass AI, service map |

### Engineering / Developer

| Document | Purpose |
|---|---|
| [Quick Start](docs/engineering/QUICKSTART.md) | Setup, deploy, teardown — single entry point for developers |
| [Operations](docs/engineering/OPERATIONS.md) | AWS resources, deployment details, runbook, testing procedures |
| [Architecture (Diagrams)](docs/engineering/ARCHITECTURE-1.md) | System architecture diagrams — PoC, Production, End-to-End |
| [Architecture (Details)](docs/engineering/ARCHITECTURE-2.md) | Two-pass detection, data flows, DB schema, design decisions FAQ |
| [Production](docs/engineering/PRODUCTION.md) | Production migration planning and handoff options (CFN, CDK, Terraform) |
| [IAM Permissions](docs/engineering/IAM-PERMISSIONS.md) | PoC (AdministratorAccess) and production (least-privilege) policies |

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 18 + TypeScript + Vite + Tailwind CSS |
| Data Fetching | TanStack Query + Axios |
| Backend API | FastAPI (Python) |
| Serverless Wrapper | Mangum (Lambda adapter for FastAPI) |
| Database | Aurora Serverless v2 (PostgreSQL 16 + pgvector) |
| Embeddings | Amazon Titan Text Embeddings v2 (1024-dim) |
| LLM | Claude Sonnet 4.6 on Amazon Bedrock |
| Infrastructure | Lambda + API Gateway + S3 + CloudFront |
| Package Manager | uv (Python) + npm (Node) |

---

## Cost & Operations

- **Cost estimate:** [docs/engineering/poc-cost-estimate.md](docs/engineering/poc-cost-estimate.md)
- **Pause Aurora** (saves cost): `aws rds stop-db-cluster --db-cluster-identifier inv-mgmt-cluster --region us-west-2`
- **Teardown all:** `uv run python deploy/teardown_all.py`
- **Production planning:** [docs/engineering/PRODUCTION.md](docs/engineering/PRODUCTION.md)
