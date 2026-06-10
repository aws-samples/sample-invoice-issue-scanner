<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Architecture Review Script — Invoice Review System

A structured walkthrough for presenting the technical architecture to stakeholders, SA peers, or customer technical leads. Complements the [demo-script.md](../../prototype/demo-script.md) (functional demo) by focusing on **design choices, trade-offs, and open questions** rather than UI clicks.

**Audience:** Technical stakeholders — architects, engineering leads, security reviewers, cost approvers.

**Duration:** ~20 minutes for full walkthrough. ~10 minutes for the executive cut (Sections 1, 3, 6, 8).

**Prerequisites:** Familiarity with the five detection rules. If the audience hasn't seen the prototype, do the functional demo first.

---

## 1. Problem Framing (2 min)

> "AnyCompany invoice approvers manually review vendor invoices for duplicate billing, cost responsibility, and revised submissions. They process ~150 invoices per day. Five specific detection patterns have been identified, ranging from simple keyword checks to AI-driven semantic comparison."

### The Five Detection Rules

| Rule | Name | What It Detects | Example |
|------|------|-----------------|---------|
| 1 | Keyword — "Issue" | Octank Equipment Rentals invoices containing the word "Issue" in the description, indicating the problem may be the customer's responsibility, not the vendor's | Invoice describes "Issue found with customer-owned equipment" — AnyCompany shouldn't pay for repairs they caused |
| 2 | Duplicate Work Order | Invoices coded to **Field Ops Outsourced Labor** GL accounts where the same work order number appears on multiple pending or completed invoices | Two invoices both cite WO #86341 under Outsourced Labor GL codes — likely billed twice for the same job |
| 3 | Keyword — "Revised" | Any invoice containing the word "Revised" in the description, indicating a previously submitted invoice was re-issued | Invoice marked "Revised" may be a corrected version of an already-paid original — risk of paying both |
| 4 | Duplicate Date + Amount | Same vendor, same site, same invoice date, same dollar amount across two invoices | Two invoices from Vendor X at Site Y, both dated 03/15 for $2,450.00 — likely the same work billed twice |
| 5 | AI Semantic Similarity | Invoices scoped to **Maintenance and HVAC Install** GL accounts from the same vendor and site that describe semantically similar work, even when invoice numbers, dates, and amounts differ | Two invoices describe "replaced compressor on rooftop unit #3" in different words — same job, different paperwork |

> Rules 1-4 are deterministic (keyword lookups and field matching). Rule 5 is the only rule that requires AI — it uses embeddings + LLM analysis to catch duplicates that structured rules cannot see.

### Key Constraint

> "The customer said: 'If I get too many hits, it becomes noise.' False positives are worse than missed flags — an approver who doesn't trust the system will ignore it entirely. Every design decision is filtered through this constraint."

---

## 2. The Three-Engine Architecture (3 min)

> "We analyzed the five user stories and found they collapse into **three engines**, not five. This is the single most important architectural decision."

| Engine | Rules | Technique | Cost | Reliability |
|--------|-------|-----------|------|-------------|
| **A — Keyword Scanner** | 1, 3 | Boolean flag lookup on pre-computed tags | Near zero | Deterministic |
| **B — Structured Matcher** | 2, 4 | SQL-style GROUP BY on normalized fields | Near zero | Deterministic |
| **C — AI Semantic Analyzer** | 5 | Embeddings pre-screen + Claude full analysis | Low (per-pair LLM call) | Probabilistic |

### Decision: Why not use AI for everything?

> "An LLM could theoretically catch all five patterns. We rejected that approach."

| Concern | Rules 1-4 (Structured) | Rule 5 (AI) |
|---|---|---|
| Cost | Negligible | Expensive |
| Reliability | 100% recall on exact matches | May miss or over-flag |
| Speed | Milliseconds | Seconds per pair |
| Auditability | "WO #86341 found on 2 invoices" | "87% semantic similarity" |
| Scalability | Linear | Quadratic with pairs |

> **Principle:** Use the cheapest, most reliable method that can solve the problem. Reserve AI for problems that genuinely require it. Rules 1-4 are solved problems — adding AI would increase cost and decrease reliability for zero benefit.

---

## 3. Four-Stage Pipeline (3 min)

> "Every invoice flows through four stages. The key insight is Stage 0 — preprocessing happens once, everything downstream operates on enriched data."

```text
AP/ERP System
    │ daily extract
    ▼
Stage 0: Preprocessing & Enrichment (12 steps)
    │ OCR → normalize → extract → tag → embed → score
    ▼
Quality Gate
    ├─► PASS → Staging Queue → Engines A, B, C → Error Report → Dashboard
    └─► FAIL → Manual Review Queue → Human correction → Re-submit
```

### Decision: Preprocessing once, not per-engine

> "Without Stage 0, each engine would re-parse the PDF, re-extract fields, and re-compute embeddings. Stage 0 does this work once at ingestion. The result is an enriched record with normalized vendor IDs, extracted work orders, keyword tags, cleaned descriptions, and pre-computed embeddings. Every downstream stage operates on this enriched record — no stage ever reads the raw PDF."

**What this buys us:**
- Keyword detection becomes a boolean flag lookup (instant)
- Vendor matching uses normalized IDs (reliable)
- Embeddings are computed once, reused for every future comparison
- Adding new detection rules only requires reading existing enriched fields

### Key dependency: The pipeline has two inputs, not one

> "Stage 0 doesn't just read the PDF. It joins two independent data sources."

| Source | Provides | How |
|---|---|---|
| **Invoice PDF** | Description text, work order numbers, line items, materials, labor hours | Textract OCR + Lambda parsing |
| **AP/ERP system** | GL codes, payment status, vendor canonical ID, site ID | Data export join on invoice # + vendor |

> "GL codes are not on the invoice PDF. They're assigned by the AP team when the invoice is entered into the ERP. Step 11 in Stage 0 joins the PDF-extracted data with AP data. This matters because Rules 2 and 5 use GL codes as a filter — without GL codes, those rules can't run."
>
> "This creates a **timing dependency**: if an invoice PDF arrives before it's been GL-coded in the ERP, Rules 1, 3, and 4 still run (they don't need GL codes), but Rules 2 and 5 are deferred until the next daily run when the GL data is available. No invoices are blocked — GL-dependent detection is delayed at most 24 hours."

### Decision: Quality gate routes failures to humans, not /dev/null

> "In production, 5-10% of invoices will have extraction issues — OCR failures, unrecognized vendor names, missing work orders. The quality gate catches these and routes them to a Manual Review Queue. An admin corrects the fields and re-submits. Nothing falls through the cracks."

---

## 4. The Two-Pass AI Architecture (3 min)

> "This is the most architecturally interesting part of the system. Rule 5 uses a two-pass approach to minimize LLM cost while preserving detection quality."

```text
Step 1: GL code filter → eliminate ~80% of invoices
Step 2: Group by Vendor + Site ID
Step 3: Pass 1 — embedding cosine similarity (threshold: 0.70) → eliminate ~85% of pairs
Step 4: Pass 2 — Claude full analysis (threshold: 0.85) → flag survivors
Step 5: Flagged pairs appear on dashboard with structured explanation
```

### Five key decisions in this pipeline

**Decision 1: Pairwise comparison, not clustering.**

> "We compare each new invoice against each historical invoice in its Vendor + Site group. We don't cluster all invoices and look for groups. Pairwise is more precise — the question is always 'does this new invoice look like something we've already seen?' rather than 'which invoices look alike?' Clustering produces more false positives because it conflates routine similarity with suspicious similarity."

**Decision 2: 60-day lookback for AI, not 90-day.**

> "Structured rules use a 90-day window because field comparison is free. For AI, every additional historical invoice is an additional embedding comparison (cheap) and a potential LLM call (expensive). Beyond 60 days, legitimate repeat visits — quarterly maintenance, seasonal HVAC work — start creating noise. The 60-day window is a cost-control lever. We can tune it based on actual duplicate gap data from the customer."

> **Open question:** What's the longest gap between an original and duplicate invoice submission? That answer calibrates this window.

**Decision 3: GL code filter narrows the pool before any AI runs.**

> "The customer told us: basic tasks always look similar — filter changes, routine inspections. If you run AI on those, it's all noise. The GL code filter restricts Rule 5 to Maintenance Expense and select HVAC Install codes. This eliminates roughly 80% of invoices before any embedding math begins."

**Decision 4: Embeddings computed once at ingestion.**

> "Every invoice gets its description embedding during Stage 0 preprocessing. Pass 1 is pure vector math on pre-computed embeddings — no model calls at comparison time. When the invoice moves to the historical store, future invoices compare against that same embedding. Zero re-computation."

**Decision 5: The LLM explains, not just scores.**

> "Pass 2 doesn't just return a number. Claude produces structured analysis: overview, specific similarities, key differences, conclusion. The approver sees *why* the pair was flagged, not just *that* it scored 92%. This transparency is what makes the 85% threshold actionable."

---

## 5. Data Architecture (2 min)

### Two-Tier Data Model

> "Invoices arrive in daily batches but duplicates can span weeks. An invoice submitted today may be a duplicate of one approved 3 weeks ago."

| Tier | Contents | Purpose |
|---|---|---|
| **Staging Queue** | Today's new invoices | Compared against historical store by all engines |
| **Historical Invoice Store** | All processed invoices within lookback window | Reference corpus for Rules 2, 4, 5 |

> "After processing, each invoice moves from staging to the historical store. Old invoices beyond the lookback window are archived."

### Decision: Aurora pgvector — one database for everything

> "We need structured queries for Rules 2 and 4 (GROUP BY, JOIN, window functions) and vector similarity search for Rule 5. Two options:"

| | Aurora pgvector | DynamoDB + OpenSearch |
|---|---|---|
| Structured queries | Native SQL | Limited (DynamoDB scan/query) |
| Vector search | pgvector `<=>` operator, HNSW index | OpenSearch kNN (purpose-built) |
| Operational | One database | Two services, data sync needed |
| Scale ceiling | ~10K invoices/day | ~100K+ invoices/day |
| Cost | Lower (Serverless v2, scales to zero) | Higher (OpenSearch minimum cluster always on) |

> "At ~150 invoices/day, Aurora pgvector is the right choice. One database, one query language, simpler ops. We'd move to OpenSearch only if vector query latency becomes an issue at 10x scale — which is not a near-term concern."

> **Open question:** What is the actual invoice volume per vendor per site per month? Validates the Aurora pgvector choice and AI comparison cost estimate.

### Lookback Windows

| Rule | Window | Rationale |
|---|---|---|
| 2 — Work Order | 90 days | Long maintenance cycles, cheap lookup |
| 4 — Date + Amount | 90 days | Late duplicate submissions, cheap lookup |
| 5 — AI Similarity | 60 days | Balance catch rate vs. AI cost + noise |
| 3 — Revised (search) | 90 days | Approver search scope, not comparison scope |

> **Open question:** Should windows be configurable per rule without code changes? Recommended yes — it's a config parameter, not a code change.

---

## 6. AWS Service Map (2 min)

> "Three planes, each independently scalable."

### Batch Pipeline Plane (runs daily, no user interaction)

| Stage | AWS Service | Why |
|---|---|---|
| Scheduling | EventBridge Scheduler | Cron trigger, managed |
| Orchestration | Step Functions (Express) | Visual workflow, built-in retry, <5 min execution |
| PDF extraction | Amazon Textract | Purpose-built for invoices — tables, forms, varied layouts |
| Embeddings | Bedrock — Titan Text Embeddings v2 | Managed, 1024-dim, pay-per-use |
| LLM analysis | Bedrock — Claude Sonnet | Best structured analysis quality |
| Detection engines | Lambda | Stateless, auto-scales |

### Interactive Plane (React UI + REST API)

| Component | AWS Service | Why |
|---|---|---|
| Frontend | CloudFront + S3 | Static React app, global CDN |
| API | API Gateway + Lambda (Express via serverless-http) | 1:1 map from prototype to production |
| Auth | Cognito | User pools, JWT tokens |
| Email | SES | Vendor clarification emails |

### Agent Plane (optional — Phase 4)

| Component | AWS Service | Why |
|---|---|---|
| Runtime | AgentCore Runtime | Managed container, ARM64, auto-scaling |
| LLM | Bedrock — Claude Sonnet (ConverseStream) | Same model as batch, streaming responses |
| Tools | Strands `@tool` → Aurora queries | Same database, same data |

### Shared Infrastructure

| Component | AWS Service |
|---|---|
| Data store | Aurora PostgreSQL Serverless v2 + pgvector |
| Monitoring | CloudWatch (logs, metrics, alarms) |
| Auth | Cognito (shared across Interactive + Agent planes) |

### Decision: Step Functions Express, not Standard

> "The full Stage 0 pipeline processes ~150 invoices in under 5 minutes. Express Workflows are significantly cheaper for short-duration runs and have synchronous execution — we know immediately if the pipeline failed. Standard Workflows are for long-running processes (hours/days), which this is not."

### Decision: Textract Standard, not Queries

> "Textract has two modes: Standard extracts all text and tables. Queries lets you ask specific questions like 'What is the work order number?' — at roughly 10x the per-page cost. We chose Standard + Lambda-based field parsing. The cost difference isn't justified when our Stage 0 preprocessing already handles field extraction reliably via regex and positional logic."

> **Open question:** If field extraction accuracy is too low on diverse vendor formats, Textract Queries becomes the fallback. Need to validate against real invoice corpus.

---

## 7. Cost Model

> See [poc-cost-estimate.md](../../docs/engineering/poc-cost-estimate.md) for the full cost breakdown and scaling levers.
>
> Key insight: "The two-pass architecture is the primary cost lever. Without the embedding pre-screen, the LLM would run on all ~100 candidate pairs per day instead of ~15. The pre-filter reduces LLM calls by ~85%."

---

## 8. Open Architecture Decisions (3 min)

These are decisions that require customer input or real-world data to finalize.

### Decided (with rationale)

| # | Decision | Choice | Rationale |
|---|---|---|---|
| D1 | AI for all rules vs. targeted | Targeted — AI for Rule 5 only | Cost, reliability, auditability |
| D2 | Clustering vs. pairwise | Pairwise comparison | Precision, fewer false positives |
| D3 | AI lookback window | 60 days | Cost control; 90-day adds noise |
| D4 | Database | Aurora pgvector | One DB for structured + vector; sufficient at 150 inv/day |
| D5 | Pipeline orchestration | Step Functions Express | <5 min execution, cheaper than Standard |
| D6 | PDF extraction | Textract Standard + Lambda parsing | 10x cheaper than Queries mode |
| D7 | Embedding model | Titan Text Embeddings v2 | Managed, low cost, 1024-dim sufficient |
| D8 | LLM for Pass 2 | Claude Sonnet on Bedrock | Best structured analysis quality at reasonable cost |
| D9 | Agent placement | Optional Phase 4 supplement | Core system doesn't need an agent |
| D10 | Preprocessing | Single Stage 0 at ingestion | Parse once, reuse everywhere |

### Open (requires customer input)

| # | Question | Impact | Default Assumption |
|---|---|---|---|
| O1 | Longest gap between original and duplicate invoice? | Calibrates lookback windows | 60 days for AI, 90 for structured |
| O2 | Do rejected invoices get re-submitted? | Whether rejected invoices stay in historical store | Yes — keep them |
| O3 | Invoice volume per vendor/site/month? | Validates Aurora choice and AI cost estimate | ~5 per group in 60-day window |
| O4 | AP/ERP integration method? | Build pattern: API vs file export vs DB query | File export (CSV/SFTP) |
| O5 | Batch vs event-driven? | Architecture: daily run vs real-time processing | Batch (daily 6:00 AM) |
| O6 | Configurable windows per rule? | Whether lookback is a config param or code change | Yes — config param |
| O7 | Similar amounts in Rule 4? | Exact match vs tolerance band (e.g., within 5%) | Exact match initially |
| O8 | Invoice description source? | Structured text from AP vs OCR from PDF | Need customer answer |
| O9 | Agent access model? | All approvers vs admin/analyst only | Analyst only (Phase 4) |
| O10 | Notification channel? | Dashboard only vs email/Slack/AP integration | Dashboard only (Phase 1-3) |
| O11 | GL code timing lag? | If GL codes arrive after the daily pipeline run, Rules 2 and 5 miss invoices on first pass | Deferred evaluation — re-run GL-dependent rules on next cycle |
| O12 | Is the GL filter on Rule 2 necessary? | Duplicate work order is suspicious regardless of GL code. GL filter narrows scope but may not be needed — unlike Rule 5, where it's essential to avoid noise from routine tasks | Run Rule 2 on all invoices (no GL filter); validate with customer whether they want it scoped to Outsourced Labor only |

> "Of these, O1, O3, O4, and O11 are the highest priority. O1 validates our lookback window. O3 validates our cost estimate. O4 determines how we ingest data. O11 determines whether we need a deferred-evaluation strategy for GL-dependent rules."

---

## 9. Security & Compliance Considerations (1 min)

| Concern | Approach |
|---|---|
| **Data at rest** | Aurora encryption (AES-256, AWS-managed keys). S3 SSE for PDFs. |
| **Data in transit** | TLS everywhere — API Gateway, Bedrock API, Aurora connections |
| **Auth** | Cognito user pools, JWT tokens on every API call |
| **Least privilege** | Lambda execution roles scoped to specific Aurora tables and Bedrock models |
| **Audit trail** | CloudWatch logs for all pipeline executions and approver actions |
| **PII in invoices** | Invoice data may contain vendor contact info, site addresses. No customer PII expected. Validate with customer. |
| **AI data handling** | Bedrock does not store or train on customer data. Embeddings and LLM calls are transient. |
| **Multi-tenancy** | Single-tenant deployment. One Aurora instance per customer. |

> **Open question:** Does the customer have specific compliance requirements (SOC 2, HIPAA, PCI) that affect service selection or data residency?

---

## 10. Prototype-to-Production Gap Analysis (1 min)

> "The prototype demonstrates the UX and detection logic. Here's what changes for production."

| Component | Prototype | Production | Effort |
|---|---|---|---|
| Data source | Hardcoded JSON | AP/ERP integration (API/SFTP) | Medium |
| PDF extraction | Pre-extracted text | Amazon Textract | Small |
| Vendor normalization | Lookup table | AP system canonical IDs + fuzzy matching [OrgMas, VendorMas ?] | Small |
| Embeddings | Pre-computed in JSON | Titan Embeddings on Bedrock (Stage 0) | Small |
| AI analysis (Pass 2) | Pre-canned JSON | Claude on Bedrock (live) | Small |
| Database | In-memory arrays | Aurora PostgreSQL + pgvector | Medium |
| Auth | None | Cognito | Small |
| Pipeline | None (static data) | Step Functions + Lambda | Medium |
| Quality gate | Skipped | Confidence scoring + manual review | Small |
| Agent (CUJ 6) | Simulated responses | Strands on AgentCore | Medium |
| **Total production gap** | | | **~8-12 weeks** |

> "The highest-effort items are the AP/ERP integration (depends on their system's API surface) and the Aurora migration (schema design, data migration scripts, query optimization). The AI components — Textract, embeddings, Claude — are the easiest to productionize because Bedrock is a managed API call."

---

## Appendix: Reference Documents

| Document | Location | Contents |
|---|---|---|
| Solution Design (full) | [solution-design-v1.md](../../PRIVATE/requirements/solution-design-v1.md) | Pipeline stages, data model, detection rules, cost estimates |
| User Journeys | [02-user-journeys.md](../../PRIVATE/requirements/02-user-journeys.md) | 6 CUJs with wireframes and acceptance criteria |
| Original Requirements | [01-requirements-v2.md](../../PRIVATE/requirements/01-requirements-v2.md) | 5 user stories with sample invoices |
| Architecture Diagrams | [architecture-viewpoint.md](architecture-viewpoint.md) | Mermaid diagrams: pipeline, two-pass AI, three-plane architecture |
| Functional Demo Script | [demo-script.md](../../prototype/demo-script.md) | 9-act UI walkthrough with talking points |
