<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Architecture Viewpoint

## Detection Pipeline

```mermaid
flowchart LR
    A[Invoice PDF] --> B[Stage 0: Preprocessing]
    B --> C{Quality Gate}
    C -->|Pass| D[Staging Queue]
    C -->|Fail| E[Manual Review Queue]
    D --> F[Engine A: Keyword Scanner]
    D --> G[Engine B: Structured Matcher]
    D --> H[Engine C: AI Semantic Analyzer]
    F --> I[Error Report]
    G --> I
    H --> I
    I --> J[Dashboard]

    style B fill:#7B6B8D,stroke:#5F5570,color:#fff
    style E fill:#B85C5C,stroke:#964A4A,color:#fff
    style I fill:#4A6FA5,stroke:#3A5A8A,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

## Two-Pass AI for Rule 5

```mermaid
flowchart TD
    A[Enriched Invoice Pairs] --> B[Pass 1: Embedding Cosine Similarity]
    B --> C{Score >= 0.70?}
    C -->|No| D[Dismiss — Not Similar]
    C -->|Yes| E[Pass 2: Full LLM Analysis]
    E --> F{Score >= 0.85?}
    F -->|No| D
    F -->|Yes| G[Flag for Review]

    style B fill:#7B6B8D,stroke:#5F5570,color:#fff
    style E fill:#C17C4E,stroke:#A0663D,color:#fff
    style G fill:#B85C5C,stroke:#964A4A,color:#fff
    style D fill:#5B9279,stroke:#4A7A64,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

## Data Model

```mermaid
flowchart LR
    A[Daily Invoice Batch] --> B[Stage 0 Preprocessing]
    B --> C[Staging Queue]
    C --> D[Detection Engines]
    D --> E[Error Report]
    C -->|After processing| F[Historical Invoice Store]
    F -->|90-day lookback| D

    style D fill:#7B6B8D,stroke:#5F5570,color:#fff
    style F fill:#6B7B8F,stroke:#556575,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

## Three-Plane Architecture

```mermaid
flowchart LR
    subgraph Batch["Batch Pipeline Plane (daily)"]
        direction TB
        EB[EventBridge Scheduler] --> SF[Step Functions]
        SF --> L0[Lambda: Textract]
        SF --> L1[Lambda: Normalize/Extract]
        SF --> L2[Lambda: Titan Embeddings]
        SF --> L3[Lambda: Quality Gate]
        SF --> L4[Lambda: Keyword Scanner]
        SF --> L5[Lambda: Structured Matcher]
        SF --> L6a[Lambda: AI Pass 1 — pgvector]
        SF --> L6b[Lambda: AI Pass 2 — Bedrock Claude]
    end

    subgraph Interactive["Interactive Plane (REST API + UI)"]
        direction TB
        CF[CloudFront + S3] --> APIGW[API Gateway]
        APIGW --> LambdaAPI[Lambda: Express]
    end

    subgraph Agent["Agent Plane (optional — Phase 4)"]
        direction TB
        ChatUI[React Chat UI] --> APIGW2[API Gateway]
        APIGW2 --> AC[AgentCore Runtime]
        AC --> SA[Strands Agent]
        SA --> Tools[Agent Tools]
    end

    DB[(Aurora pgvector)] --- Batch
    DB --- Interactive
    DB --- Agent
    Bedrock[Amazon Bedrock] --- Batch
    Bedrock --- Agent
    Cognito[Cognito Auth] --- Interactive
    Cognito --- Agent

    style Batch fill:#5B9279,stroke:#4A7A64,color:#fff
    style Interactive fill:#4A6FA5,stroke:#3A5A8A,color:#fff
    style Agent fill:#7B6B8D,stroke:#5F5570,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

## Agent Plane Detail (CUJ 6 — Optional)

```mermaid
flowchart TD
    A[User types NL query in chat UI] --> B[API Gateway + Cognito JWT]
    B --> C[AgentCore Runtime]
    C --> D[Strands Agent<br/>Claude Sonnet on Bedrock]

    D --> E{Agent selects tools}
    E --> F[query_flagged_invoices]
    E --> G[get_invoice_detail]
    E --> H[get_ai_similarity]
    E --> I[search_historical]
    E --> J[get_pipeline_health]
    E --> K[generate_email]
    E --> L[analyze_spending]

    F --> M[(Aurora pgvector)]
    G --> M
    H --> M
    I --> M
    J --> M
    L --> M
    K --> N[Bedrock Claude]

    D --> O[Structured response<br/>text + tables + recommendations]
    O --> A

    style C fill:#7B6B8D,stroke:#5F5570,color:#fff
    style D fill:#C17C4E,stroke:#A0663D,color:#fff
    style M fill:#6B7B8F,stroke:#556575,color:#fff
    style N fill:#C17C4E,stroke:#A0663D,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

## AWS Service Map

| Component | AWS Service | Plane |
|---|---|---|
| PDF extraction | Amazon Textract | Batch |
| Embeddings | Bedrock — Titan Text Embeddings v2 | Batch |
| LLM analysis (Pass 2) | Bedrock — Claude Sonnet | Batch |
| Pipeline orchestration | Step Functions (Express) | Batch |
| Detection engines | Lambda | Batch |
| Scheduling | EventBridge Scheduler | Batch |
| Historical store + vector search | Aurora PostgreSQL Serverless v2 + pgvector | Shared |
| Frontend hosting | CloudFront + S3 | Interactive |
| REST API | API Gateway + Lambda (Express) | Interactive |
| Auth | Cognito | Shared |
| Agent runtime | AgentCore Runtime | Agent |
| Agent LLM | Bedrock — Claude Sonnet (ConverseStream) | Agent |
| Agent tools | Strands `@tool` functions → Aurora queries | Agent |
| Email | SES | Interactive + Agent |
| Monitoring | CloudWatch | All |

See [solution-design-v1.md](../../PRIVATE/requirements/solution-design-v1.md) for the full architecture design.
