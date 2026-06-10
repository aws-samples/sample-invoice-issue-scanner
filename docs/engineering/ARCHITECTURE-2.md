<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Architecture Details — Detection, Flows, Schema & FAQ

> Two-pass detection logic, data flows, cost control, database schema, and design decisions.
>
> For system architecture diagrams (PoC, Production, End-to-End), see [ARCHITECTURE-1.md](ARCHITECTURE-1.md).

---

## Two-Pass Duplicate Detection — Filter & Judge

### The Problem

When a new invoice arrives, the system must determine: **"Have we already been billed for this work?"**

Naively, you'd compare the new invoice against every historical invoice using GenAI — but that's expensive. If you have 500 invoices from the past 60 days for the same vendor/site, that's 500 LLM calls per new invoice.

**One sentence:** "Pass 1 (Filter) asks 'do these invoices look alike?' cheaply using math; Pass 2 (Judge) asks 'are these invoices actually the same work?' expensively using AI reasoning."

---

### The Funnel

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    NEW INVOICE ARRIVES                                   │
│              Vendor: V1  |  Site: S1  |  new-inv-01                     │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  PRE-FILTER (SQL)                                                       │
│  ─────────────────                                                      │
│  Same vendor (V1) + Same site (S1) + Last 60 days                       │
│                                                                         │
│  Result: 50 candidate invoices                                          │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  PASS 1 — FILTER (pgvector cosine similarity)                Cost: ~$0  │
│  ────────────────────────────────────────────                           │
│  Compute cosine similarity between new-inv-01's embedding               │
│  and all 50 candidates.                                                 │
│                                                                         │
│  Threshold: ≥ 0.50 cosine similarity                                    │
│                                                                         │
│  ┌──────────────────────────────────────────────────────────┐           │
│  │  50 invoices scored:                                     │           │
│  │                                                          │           │
│  │   INV-301  ████████████████████████████████  0.92  ──┐   │           │
│  │   INV-288  ██████████████████████████████    0.87  ──┤   │           │
│  │   INV-445  █████████████████████████         0.73  ──┤   │           │
│  │   INV-399  ███████████████████████           0.68  ──┤   │           │
│  │   INV-512  ████████████████████              0.58  ──┘   │           │
│  │   - - - - - - - - - - - - - - 0.50 threshold - - - - -  │           │
│  │   INV-100  █████████████████                 0.48  ✗     │           │
│  │   INV-203  ██████████████                    0.41  ✗     │           │
│  │   INV-077  █████████                         0.29  ✗     │           │
│  │   ...      ████                              0.12  ✗     │           │
│  │   (45 invoices eliminated)                               │           │
│  └──────────────────────────────────────────────────────────┘           │
│                                                                         │
│  Result: 5 invoices pass threshold → sent to Pass 2                     │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │  90% reduction (50 → 5)
                                  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  PASS 2 — JUDGE (Claude on Bedrock)                  Cost: 10 LLM calls │
│  ──────────────────────────────────                                     │
│  Compare new-inv-01 against each of the 5 candidates:                   │
│  Pairs = n × (n-1) / 2 = 5 × 4 / 2 = 10 pairwise comparisons          │
│                                                                         │
│  Each pair gets:                                                        │
│  • Structured analysis (vendor, amounts, dates, descriptions)           │
│  • Semantic understanding of work performed                             │
│  • Similarity score (0.0 – 1.0) with explanation                        │
│  • Recommendation: FLAG / REVIEW / CLEAR                                │
│                                                                         │
│  ┌──────────────────────────────────────────────────────────┐           │
│  │  new-inv-01 vs INV-301:  Score 0.94 → FLAG (duplicate)  │           │
│  │  new-inv-01 vs INV-288:  Score 0.35 → CLEAR (floor 3    │           │
│  │                          vs floor 7, distinct scope)     │           │
│  │  new-inv-01 vs INV-445:  Score 0.88 → FLAG (same work   │           │
│  │                          order, resubmitted)             │           │
│  │  new-inv-01 vs INV-399:  Score 0.22 → CLEAR (different  │           │
│  │                          equipment, same vendor)         │           │
│  │  new-inv-01 vs INV-512:  Score 0.41 → CLEAR (routine    │           │
│  │                          maintenance, different month)   │           │
│  │  INV-301 vs INV-445:    Score 0.91 → FLAG (cluster)     │           │
│  │  ... (4 more pairs)                                      │           │
│  └──────────────────────────────────────────────────────────┘           │
│                                                                         │
│  Result: 2 flagged as likely duplicates, 3 cleared                      │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  HUMAN REVIEW DASHBOARD                                                 │
│  ─────────────────────                                                  │
│  Analyst sees flagged pairs with:                                       │
│  • AI-generated explanation of why they match                           │
│  • Side-by-side invoice details                                         │
│  • Confidence score                                                     │
│  • One-click approve/dismiss                                            │
└─────────────────────────────────────────────────────────────────────────┘
```

> **Human-in-the-Loop (mandatory):** This system flags invoices for human review only. No automated payment decisions, approvals, or rejections are made by the AI. All AI-generated similarity scores and recommendations require human validation before any business action is taken. The AI assists the analyst — it does not replace them.

---

### Cost Justification

| Approach | LLM Calls per New Invoice | At 100 invoices/day |
|----------|--------------------------|---------------------|
| Brute force (compare against all) | 500 | 50,000 calls/day |
| **Two-pass (this system)** | **10** | **1,000 calls/day** |

**Pass 1 eliminates ~90% of candidates at near-zero cost** (vector math in PostgreSQL). Only the closely-clustered survivors reach the expensive GenAI comparison.

---

### Detection Flow (Mermaid)

```mermaid
flowchart TD
    Ingest["Invoice Ingested"] --> Embed["Generate Embedding\n(Titan Text v2, 1024-dim)"]
    Embed --> Store["Store in Aurora\n(invoices.embedding column)"]

    Store --> Filter["Pre-Filter\n• Same vendor\n• Same site\n• GL code match\n• Within lookback window"]

    Filter --> Cosine["Pass 1: Filter\n(pgvector Cosine)\n1 - (embedding <=> target)"]
    Cosine -->|"≥ 0.50 threshold"| Candidates["Candidate Pairs"]
    Cosine -->|"< 0.50"| Dismiss1["Dismissed\n(different work)"]

    Candidates --> Claude["Pass 2: Judge\n(Claude on Bedrock)\nStructured JSON analysis"]
    Claude -->|"AI score ≥ 0.85"| Flag["FLAG_FOR_REVIEW\n(shown in Dashboard)"]
    Claude -->|"AI score 0.70–0.85"| Clarify["NEEDS_CLARIFICATION"]
    Claude -->|"AI score < 0.70"| Dismiss2["DISMISS"]

    style Cosine fill:#7B6B8D,stroke:#5F5570,color:#fff
    style Claude fill:#C17C4E,stroke:#A0663D,color:#fff
    style Flag fill:#B85C5C,stroke:#964A4A,color:#fff
    style Clarify fill:#B8A44C,stroke:#9A8A3D,color:#fff
    style Dismiss1 fill:#5B9279,stroke:#4A7A64,color:#fff
    style Dismiss2 fill:#5B9279,stroke:#4A7A64,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

---

### Understanding Results: Confusion Matrix

```
                        GROUND TRUTH
                 ┌──────────────┬──────────────┐
                 │  IS a dupe   │ NOT a dupe   │
    ┌────────────┼──────────────┼──────────────┤
    │ System     │              │              │
  D │ FLAGS it   │  TRUE POS    │  FALSE POS   │
  E │ (high      │  ✓ Correct   │  ✗ Noisy     │
  T │  score)    │              │              │
  E ├────────────┼──────────────┼──────────────┤
  C │ System     │              │              │
  T │ CLEARS it  │  FALSE NEG   │  TRUE NEG    │
  I │ (low       │  ✗ Missed    │  ✓ Correct   │
  O │  score)    │              │              │
  N └────────────┼──────────────┼──────────────┘
```

**True Positive** (system flags it → it IS a duplicate):
> "INV-301 and new-inv-01 describe identical HVAC compressor replacement on Building A roof unit. Same work order reference, same dollar amount, submitted 3 days apart. This is a resubmission."

Pass 2 score: **HIGH (0.85–1.0)**. The system correctly caught a duplicate.

**False Positive** (system flags it → it is NOT a duplicate):
> "INV-288 and new-inv-01 both describe HVAC maintenance for Vendor V1 at Site S1. However, INV-288 covers floor 3 units while new-inv-01 covers floor 7 units. Different equipment, different work orders."

Pass 1 brought it forward (embeddings are similar), but Pass 2 scores it **LOW (0.2–0.4)** and clears it. The system worked correctly — Pass 2's job is exactly to catch these.

**True Negative** (system ignores it → it is NOT a duplicate):
> The 45 invoices eliminated in Pass 1. They scored below 0.50 cosine similarity — different service types, different equipment, different time periods.

This is the majority of invoices and the entire reason Pass 1 exists. You never see these because they never reach the expensive step.

**False Negative** (system misses it → it IS a duplicate):
> A vendor resubmits the same work but rewrites the description completely — e.g., original says "quarterly HVAC preventive maintenance per contract #4401" and the resubmission says "seasonal cooling system inspection and filter service". Embeddings diverge below 0.50.

This is the **risk** of the two-pass design. Mitigations:

1. **Lower the Pass 1 threshold** (0.50 → 0.40) — catches more but costs more
2. **Embed structured fields** alongside descriptions — more robust to rewording
3. **Periodic full-scan audit** — monthly batch Pass 2 on all invoices as a safety net
4. **Amount-based trigger** — same vendor + site + amount ± 5% within 30 days forces Pass 2

In practice, false negatives are rare because vendors use similar templates and the embedding model captures semantic meaning.

---

### Threshold Tuning

```
     More False Negatives                    More False Positives
     (missed duplicates)                     (unnecessary Pass 2 calls)
            ◄────────────────────────────────────────────►

   0.70      0.60      0.50 (default)      0.40      0.30
    │         │         │                   │         │
    │         │         ■ Balanced          │         │
   Tight ─── ─── ─── ─── ─── ─── ─── ─── ─── ─── Loose
   (cheap, risky)                       (expensive, thorough)
```

| Threshold | Pass 2 Volume | Risk |
|-----------|--------------|------|
| 0.70 | Very low | May miss duplicates with varied wording |
| 0.60 | Low | Good for standardized vendor templates |
| **0.50** | **Moderate** | **Recommended default — balanced** |
| 0.40 | High | Catches rewording, costs more |
| 0.30 | Very high | Approaches brute-force, diminishing returns |

**The tradeoff:** The threshold controls where you sit on the cost-vs-coverage dial. Start at 0.50, monitor false negatives in the first month, adjust if needed.

## Vendor Clarification Email Flow

```mermaid
sequenceDiagram
    participant User as Approver (Browser)
    participant UI as React UI
    participant API as FastAPI Server
    participant Bedrock as Amazon Bedrock<br/>(Claude Sonnet 4.5)

    User->>UI: Click "Request Vendor Clarification"
    activate UI
    UI->>UI: setShowClarification(true)
    UI->>UI: clarificationMutation.mutate(data)

    UI->>API: POST /api/ai-similarity/generate-clarification
    activate API
    Note right of UI: Body: { invoice_id_1, invoice_id_2,<br/>similarity_score, overview,<br/>similarities[], differences[],<br/>conclusion, inv1{}, inv2{} }

    API->>API: Validate via Pydantic (ClarificationRequest)
    API->>API: Format CLARIFICATION_PROMPT<br/>with real invoice data

    API->>Bedrock: bedrock.converse()
    activate Bedrock
    Note right of API: modelId: claude-sonnet-4-5<br/>maxTokens: 1024<br/>temperature: 0.3

    Bedrock->>Bedrock: Generate professional email<br/>citing actual equipment,<br/>dates, amounts, repairs
    Bedrock-->>API: { content: [{ text: "Subject: ..." }] }
    deactivate Bedrock

    API-->>UI: { email: "<generated text>", model: "..." }
    deactivate API

    UI->>UI: setClarificationEmail(result.email)
    UI->>User: Display editable textarea<br/>with AI-generated email
    deactivate UI

    User->>UI: Edit email if needed
    User->>UI: Click "Copy to Clipboard" or "Send"
```

## Dashboard Data Flow

```mermaid
flowchart LR
    subgraph Static["Static Rules (Engines A & B)"]
        R1["Rule 1: Keyword 'Issue'"]
        R2["Rule 2: Dup Work Order"]
        R3["Rule 3: Keyword 'Revised'"]
        R4["Rule 4: Dup Date + Amount"]
    end

    subgraph Live["Live API (Engine C)"]
        API2["GET /candidates"]
        DB2["Aurora: similarity_results"]
    end

    Static --> Merge["Merge in Dashboard.tsx"]
    Live --> API2
    API2 --> DB2
    DB2 -->|"pairs with AI score ≥ 0.85"| Merge

    Merge --> Table["Dashboard Table\n(sorted by rule type)"]
    Table -->|"Click rule 5 row"| Detail["AI Similarity Detail View"]

    style Static fill:#4A6FA5,stroke:#3A5A8A,color:#fff
    style Live fill:#C17C4E,stroke:#A0663D,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

## Cost Control Architecture

```mermaid
flowchart TD
    subgraph Population["Full Invoice Population"]
        All["1,500 invoices\n(90-day lookback)"]
    end

    subgraph PreFilter["Pre-Filters (Free — SQL only)"]
        V["Same Vendor"] --> S["Same Site"]
        S --> GL["GL Code Match"]
        GL --> Date["Date Window"]
    end

    subgraph Pass1Cost["Pass 1 (Near-free — pgvector)"]
        Cosine2["Cosine Similarity\n~200 pairs evaluated"]
    end

    subgraph Pass2Cost["Pass 2 (Paid — Bedrock LLM)"]
        LLM["Claude Sonnet 4.5\n~5 pairs analyzed per run"]
    end

    All -->|"~75% eliminated"| V
    Date -->|"~80% eliminated"| Cosine2
    Cosine2 -->|"threshold ≥ 0.50\n~70% eliminated"| LLM
    LLM --> Result["8-12 pairs flagged"]

    style Population fill:#6B7B8F,stroke:#556575,color:#fff
    style PreFilter fill:#5B9279,stroke:#4A7A64,color:#fff
    style Pass1Cost fill:#7B6B8D,stroke:#5F5570,color:#fff
    style Pass2Cost fill:#B85C5C,stroke:#964A4A,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

## File-Level Architecture

```mermaid
flowchart TD
    subgraph Config["Configuration"]
        PipelineJSON["pipeline/pipeline_config.json\n(tunable thresholds)"]
        ConfigPy["pipeline/config.py\n(loads JSON + defaults)"]
        AuroraJSON["deploy/aurora_config.json\n(DB connection)"]
    end

    subgraph Pipeline2["Pipeline (pipeline/engine_c/)"]
        Pass1Py["pass1_embeddings.py\n• find_similar_invoices()\n• find_all_candidates()"]
        Pass2Py["pass2_analysis.py\n• analyze_pair()\n• Bedrock Converse API"]
        PromptsPy["prompts.py\n• SYSTEM_PROMPT\n• USER_PROMPT_TEMPLATE"]
        OrchestratorPy["orchestrator.py\n• run_all()\n• save_result()"]
    end

    subgraph API2["API Server (app/api-server/)"]
        MainPy["main.py\n(FastAPI + CORS)"]
        DbPy["db.py\n(connection pool)"]
        RoutesSim["routes/similarity.py\n• GET /candidates\n• GET /{id1}/{id2}\n• POST /generate-clarification"]
        RoutesInv["routes/invoices.py\n• GET /invoices\n• GET /health"]
    end

    subgraph UILayer["UI (app/ui/src/)"]
        ClientTS["api/client.ts\n(Axios + TanStack Query hooks)"]
        DashboardTSX["pages/Dashboard.tsx"]
        AISimilarityTSX["pages/AISimilarity.tsx"]
    end

    PipelineJSON --> ConfigPy
    AuroraJSON --> ConfigPy
    ConfigPy --> Pass1Py
    ConfigPy --> Pass2Py
    PromptsPy --> Pass2Py
    Pass1Py --> OrchestratorPy
    Pass2Py --> OrchestratorPy

    ConfigPy --> RoutesSim
    Pass1Py --> RoutesSim
    Pass2Py --> RoutesSim
    DbPy --> RoutesSim
    MainPy --> RoutesSim
    MainPy --> RoutesInv

    ClientTS --> DashboardTSX
    ClientTS --> AISimilarityTSX

    style Config fill:#6B7B8F,stroke:#556575,color:#fff
    style Pipeline2 fill:#7B6B8D,stroke:#5F5570,color:#fff
    style API2 fill:#5B9279,stroke:#4A7A64,color:#fff
    style UILayer fill:#4A6FA5,stroke:#3A5A8A,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

## Database Schema (ER Diagram)

```mermaid
erDiagram
    invoices {
        VARCHAR invoice_id PK "e.g. INV-001"
        VARCHAR invoice_num
        VARCHAR vendor_raw
        VARCHAR vendor_normalized
        VARCHAR site_id
        VARCHAR site_address
        DATE invoice_date
        DATE service_date
        NUMERIC amount
        VARCHAR status "PENDING | APPROVED | FLAGGED"
        VARCHAR customer_responsible
        TEXT_ARRAY work_orders "TEXT[]"
        TEXT_ARRAY gl_codes_distinct "TEXT[]"
        TEXT description_raw
        TEXT description_cleaned
        JSONB line_items
        JSONB keyword_tags
        JSONB labor_summary
        JSONB materials
        FLOAT extraction_confidence
        VECTOR embedding "vector(1024)"
        TIMESTAMP date_ingested
    }

    similarity_results {
        SERIAL id PK
        VARCHAR invoice_id_1 FK
        VARCHAR invoice_id_2 FK
        FLOAT pass1_score "Cosine similarity"
        FLOAT pass2_score "Claude AI score"
        TEXT overview
        JSONB similarities
        JSONB differences
        TEXT conclusion
        VARCHAR recommendation "FLAG_FOR_REVIEW | NEEDS_CLARIFICATION | DISMISS"
        TIMESTAMP analyzed_at
        VARCHAR model_id "Bedrock model used"
    }

    invoices ||--o{ similarity_results : "compared as inv1"
    invoices ||--o{ similarity_results : "compared as inv2"
```

### Indexes

| Table | Index | Type | Purpose |
|---|---|---|---|
| `invoices` | `idx_invoices_embedding` | HNSW (`vector_cosine_ops`) | Fast nearest-neighbor search for Pass 1 |
| `invoices` | `idx_invoices_vendor_site` | B-tree (`vendor_normalized`, `site_id`) | Pre-filter: same vendor + same site |
| `invoices` | `idx_invoices_date` | B-tree (`invoice_date`) | Lookback window filter |
| `invoices` | `idx_invoices_status` | B-tree (`status`) | Dashboard status filtering |
| `similarity_results` | `idx_similarity_pair` | B-tree + UNIQUE (`invoice_id_1`, `invoice_id_2`) | Dedup cached results |
| `similarity_results` | `idx_similarity_score` | B-tree (`pass2_score DESC`) | Sort flagged pairs by severity |

### Useful Queries

**Invoice count and embedding coverage:**

```sql
SELECT
    COUNT(*) AS total_invoices,
    COUNT(embedding) AS with_embeddings,
    COUNT(*) - COUNT(embedding) AS missing_embeddings
FROM invoices;
```

**Browse all invoices (summary view):**

```sql
SELECT invoice_id, invoice_num, vendor_normalized, site_id,
       invoice_date, amount, status
FROM invoices
ORDER BY invoice_date DESC;
```

**Invoices by vendor and site:**

```sql
SELECT vendor_normalized, site_id, COUNT(*) AS invoice_count,
       SUM(amount) AS total_amount
FROM invoices
GROUP BY vendor_normalized, site_id
ORDER BY invoice_count DESC;
```

**View descriptions for a specific pair (demo showcase):**

```sql
SELECT invoice_id, invoice_num, vendor_normalized, amount,
       invoice_date, description_cleaned
FROM invoices
WHERE invoice_id IN ('INV-051', 'INV-052');
```

**Find candidate pairs above Pass 1 threshold:**

```sql
SELECT
    a.invoice_id AS inv1,
    b.invoice_id AS inv2,
    a.vendor_normalized,
    a.site_id,
    1 - (a.embedding <=> b.embedding) AS cosine_similarity
FROM invoices a
JOIN invoices b ON a.vendor_normalized = b.vendor_normalized
    AND a.site_id = b.site_id
    AND a.invoice_id < b.invoice_id
WHERE a.embedding IS NOT NULL AND b.embedding IS NOT NULL
    AND 1 - (a.embedding <=> b.embedding) >= 0.50
ORDER BY cosine_similarity DESC;
```

**AI similarity results (Pass 2 output):**

```sql
SELECT invoice_id_1, invoice_id_2, pass1_score, pass2_score,
       recommendation, analyzed_at
FROM similarity_results
ORDER BY pass2_score DESC;
```

**Flagged pairs only (dashboard feed):**

```sql
SELECT invoice_id_1, invoice_id_2, pass1_score, pass2_score,
       overview, recommendation
FROM similarity_results
WHERE pass2_score >= 0.85
ORDER BY pass2_score DESC;
```

---

## Design Decisions FAQ

Technical Q&A documenting key design decisions, tradeoffs, and rationale for the two-pass duplicate detection system.

---

### Q: Why is the Pass 1 (embedding) threshold set to 0.50 instead of a higher value like 0.70?

**Short answer:** To avoid missing paraphrased duplicates. A 50% embedding score can still represent a 90%+ actual duplicate when descriptions use different wording.

#### Evidence from production data

| Invoice pair | Embedding (Pass 1) | Claude (Pass 2) | Outcome |
|---|---|---|---|
| INV-051 / INV-052 | **59%** | **92%** | Same compressor replacement on RTU #3, same work order, 5-day gap |

Both invoices describe identical work (compressor #2 replacement on RTU #3, site PALM-3100, WO 120480) but use different phrasing:

- Invoice 56116: *"Found compressor #2 locked rotor, contactor pitted. Removed and replaced compressor, contactor, and filter drier..."*
- Invoice 8804: *"Diagnosed failed scroll compressor (locked rotor on megohm test) and burned contactor. Installed new Copeland ZP51 compressor..."*

Same event, same parts, same outcome — but embedding similarity was only 59%. A threshold of 0.60 or higher would have **silently missed this $3,400+ potential duplicate**.

#### Why embeddings score low on paraphrased descriptions

The embedding is computed on **only the `description_cleaned` field** — the free-text work description. It does not incorporate:

- Invoice amounts
- Service dates
- Work order numbers
- Site IDs
- Vendor names

Embeddings measure text similarity (how words and phrases overlap), not semantic equivalence of the underlying event. When two technicians describe the same repair differently — one says "locked rotor" and the other says "failed scroll compressor (locked rotor on megohm test)" — the embedding distance increases despite the same work being performed.

#### Tradeoff: Pros and Cons

| | 0.50 threshold (current) | 0.65 threshold (tighter) |
|---|---|---|
| **Pairs reaching Claude** | ~60-80 per run | ~25-35 per run |
| **LLM cost per run** | Higher (more pairs analyzed) | Lower (~50% reduction) |
| **False negatives** | Very low — catches paraphrased duplicates | 15-20% of paraphrased duplicates silently missed |
| **False positives** | Claude dismisses them (cost only, no user noise) | Fewer, but irrelevant — Claude handles these cheaply |
| **Risk exposure** | Low — near-complete coverage | Meaningful — missed duplicates = real money lost |

#### Design rationale

> We'd rather pay for Claude to dismiss 20 extra pairs per run than miss a single $3,000+ duplicate invoice.

The cost asymmetry is decisive:

- **Cost of extra Claude calls:** A few cents per pair (structured JSON, ~2K tokens in/out)
- **Cost of a missed duplicate:** The full invoice amount ($840 – $3,500+ in this dataset)

A single caught duplicate pays for thousands of Claude calls. The economically rational choice is to keep the threshold permissive and let Claude be the intelligent filter.

#### Why not lower it further (0.40 or 0.30)?

Below 0.50, the candidate set explodes with genuinely unrelated invoices — different equipment, different problems, different repairs. The pre-filters (same vendor + same site + GL code match) provide some guard, but at very low thresholds you're asking Claude to sort through noise. The cost curve bends sharply upward with diminishing returns:

| Threshold | Candidate pairs (estimated) | Duplicates caught |
|---|---|---|
| 0.70 | ~15 | Obvious text-matching duplicates only |
| 0.55 | ~45 | + moderate paraphrases |
| **0.50** | ~65 | + aggressive paraphrases (our target) |
| 0.40 | ~150+ | Marginal gain, mostly noise |

0.50 is the sweet spot: inclusive enough to catch paraphrased duplicates, tight enough that pre-filters + vector math still eliminate ~85% of the population before Claude sees anything.

#### What if cost becomes a concern in production?

Tune these levers **before** raising the embedding threshold:

1. **Tighten the lookback window** (90 → 60 → 30 days) — biggest cost impact
2. **Add date proximity pre-filter** (service dates within 14 days) — eliminates pairs months apart
3. **Cap Pass 2 pairs per run** (e.g., top 50 by cosine score) — deterministic cost ceiling
4. **Batch by priority** — run high-value invoices (>$2K) at 0.50, low-value at 0.65

The threshold should be the **last** lever you pull, because it's the only one that creates blind spots.

---

### Q: Why does Pass 1 embed only the `description_cleaned` field and not all invoice metadata?

**Short answer:** Embedding all fields (amounts, dates, vendor names) would dilute the semantic signal with structured data that's better compared exactly.

#### What gets embedded

```python
embedding = generate_embedding(bedrock_client, inv["description_cleaned"])
```

Only the free-text work description. Nothing else.

#### Why not embed everything?

| Field | Best comparison method | Why not embed? |
|---|---|---|
| Amount ($3,430 vs $3,580) | Numeric proximity | Embeddings can't do math — "3430" and "3580" are just tokens |
| Service date | Date diff | "2025-08-17" and "2025-08-22" look similar as strings but 5 days apart |
| Work order | Exact match | Already handled by Rule 2 (structured duplicate detection) |
| Vendor / Site | Exact match | Already a pre-filter — pairs must share vendor + site |
| Description | Semantic similarity | **This is what embeddings are good at** — understanding meaning |

Structured fields are compared exactly (SQL pre-filters). The description is the only field where two different strings can describe the same work — and that's precisely what embeddings measure.

#### The complementary design

```
Pre-filters (SQL):  vendor + site + GL code + date window  →  structured field matching
Pass 1 (pgvector):  description embedding similarity       →  semantic text matching  
Pass 2 (Claude):    ALL fields together                    →  holistic reasoning
```

Each layer is purpose-built for what it does best. Mixing them would make each layer worse at its job.

---

### Q: Why use a two-pass system instead of sending everything directly to the LLM?

**Short answer:** Cost. The LLM is 1000x more expensive per comparison than a vector similarity query.

#### Cost architecture

| Step | What it does | Cost per comparison |
|---|---|---|
| SQL pre-filters | Eliminates pairs that can't be duplicates | ~$0 (query on indexed columns) |
| Pass 1 (pgvector) | Vector math in PostgreSQL | ~$0 (CPU only, no API call) |
| Pass 2 (Claude) | Structured analysis with reasoning | ~$0.01–0.03 per pair |

If you have 1,500 invoices in a 90-day window, the pairwise comparison space is ~1.1 million pairs. Sending all of them to Claude would cost hundreds of dollars per run. The funnel reduces this to ~60 pairs for a few dollars total.

#### The funnel

```
1,500 invoices
    → same vendor + same site         ~200 relevant pairs (eliminated ~99.98%)
    → cosine ≥ 0.50                   ~65 candidate pairs (eliminated ~67%)
    → Claude analysis                  ~15 flagged for review (eliminated ~77%)
```

Each layer is progressively more expensive but more accurate. You only pay the expensive layer for the small set that survives the cheap layers.

---

### Q: What model is used for Pass 2 analysis and email generation?

**Claude Sonnet 4.5** on Amazon Bedrock (cross-region inference profile: `us.anthropic.claude-sonnet-4-5-20250929-v1:0`).

| Use case | Temperature | Max tokens | Rationale |
|---|---|---|---|
| Pass 2 analysis | 0.1 | 2048 | Low temperature for consistent, deterministic JSON output |
| Email generation | 0.3 | 1024 | Slightly higher for natural, varied language in emails |

Both share the same model. The temperature difference reflects the different output requirements: structured JSON needs precision, emails need fluency.

---

### Q: When does a live LLM call happen vs. a cached result?

| User action | LLM call? | Why |
|---|---|---|
| Dashboard loads | No | Reads pre-computed `similarity_results` from DB |
| Click AI Similarity row | No | Reads cached analysis from DB |
| Click "re-run analysis" | **Yes** | Explicitly requests fresh analysis (`force_rerun=true`) |
| Click "Request Vendor Clarification" | **Yes** | Email is always generated fresh (different prompt, not pre-computed) |
| Pipeline batch run (`orchestrator`) | **Yes** | Processes all new candidate pairs |

The pipeline pre-computes everything at batch time. The dashboard is read-only against cached results. Only two user actions trigger a live Bedrock call.

---

### Q: Why use Lambda for the API tier instead of AgentCore Runtime?

**Short answer:** The IRIS API is a stateless request/response service. AgentCore Runtime is purpose-built for stateful, long-running AI agent sessions — it's overkill here.

#### Comparison for the IRIS workload

| Factor | Lambda + Mangum (current) | AgentCore Runtime |
|---|---|---|
| **Designed for** | Stateless request/response APIs | Stateful AI agent sessions with long-running reasoning |
| **Execution time limit** | 15 minutes | Up to 8 hours |
| **Session model** | Stateless (each invocation is independent) | Stateful (dedicated microVM per user, persists state) |
| **Scaling** | Auto-scales per request, thousands concurrent | Auto-scales per session, microVM isolation |
| **Pricing** | Pay per 1ms of execution | Consumption-based (no charge during I/O wait on LLM) |
| **Cold start** | ~200-500ms | Higher (microVM spin-up) |
| **Built-in features** | Minimal (you add what you need) | Identity, MCP gateway, observability, OAuth out-of-box |

#### Why Lambda wins for IRIS

1. **The API is stateless.** Each request (get candidates, get analysis, generate email) is independent — no conversational memory between calls. AgentCore's session isolation (dedicated microVM per user) is wasted here.

2. **Most requests don't touch an LLM.** 95%+ of traffic is cached DB reads (dashboard, similarity detail). Lambda handles these in <50ms at near-zero cost. AgentCore's "no charge during I/O wait" benefit doesn't help when there's no I/O wait.

3. **Cold starts matter for an API.** Lambda cold starts are 200-500ms. AgentCore spins up a full microVM — heavier startup for a simple JSON response.

4. **No multi-turn sessions needed.** AgentCore shines when an agent thinks for minutes, maintains conversation state, uses tools iteratively, or persists files between turns. The IRIS API is fire-and-forget per request.

#### When AgentCore Runtime WOULD make sense for IRIS

If the product evolves to include:

| Future capability | Why AgentCore fits |
|---|---|
| **"Ask IRIS" conversational agent** | Multi-turn dialogue about invoices — user asks follow-up questions, agent remembers context |
| **Long-running batch analysis** | Processing 500+ invoice pairs in a single session (>15 min) |
| **Multi-agent collaboration** | Orchestrator agent delegating to specialist agents (analysis, email, approval routing) |
| **Autonomous tool-use loops** | Agent decides which tools to call based on intermediate findings |

#### Coexistence pattern

These aren't mutually exclusive. The recommended evolution path:

```text
Today:    API Gateway → Lambda (stateless API)

Future:   API Gateway → Lambda (stateless API — dashboard, cached reads)
              +
          AgentCore Runtime (conversational "Ask IRIS" agent — stateful sessions)
```

Lambda stays for the fast, stateless API tier. AgentCore gets added alongside it for agent-specific workloads. Same Aurora database, same Bedrock models — different hosting for different interaction patterns.

#### Alternative compute options

The customer can choose any compute tier for the API based on their operational preferences:

| Option | When to choose | Tradeoff |
|---|---|---|
| **Lambda** (PoC default) | Serverless, zero ops, pay-per-request | Cold starts (~200-500ms), 15-min max, connection pooling needed (RDS Proxy) |
| **ECS Fargate** | Always-warm containers, no cold starts, predictable latency | Must right-size tasks, pay for idle time, more config |
| **ECS on EC2** | Need GPU, large memory, or specific instance types | Full cluster management, capacity planning |
| **EC2 directly** | Full control, existing ops team comfortable with VMs | Most operational overhead, manual scaling/patching |
| **AgentCore Runtime** | Stateful agent sessions (see above) | Not suited for stateless APIs |

All options run the **same FastAPI code** — the only difference is packaging:

- **Lambda:** Mangum adapter wraps the ASGI app
- **ECS/EC2:** uvicorn runs directly (same as local dev)

The PoC uses Lambda because it requires zero infrastructure decisions (no cluster sizing, no instance types, no ASGs). The customer can migrate to ECS or EC2 post-PoC without code changes — only the deployment script and networking config change.

#### Decision summary

> Use Lambda when the work is: receive request → query DB or call LLM once → return response.
> Use AgentCore Runtime when the work is: start session → reason iteratively → use tools → maintain state → respond over time.
