<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Architecture & Design

> System architecture, Mermaid diagrams, database schema, and design decisions.

---

## PoC Architecture (Current)

```mermaid
flowchart TD
    subgraph Local["Developer Machine"]
        UI["React UI\n(Vite dev server, port 3000)"]
        API["FastAPI Server\n(uvicorn, port 8000)"]
        Pipeline["Engine C Pipeline\n(Python modules)"]
    end

    subgraph AWS["AWS Cloud (us-west-2)"]
        Aurora["Aurora Serverless v2\n(PostgreSQL 16 + pgvector)\n🔒 SG: deployer IP only"]
        Bedrock["Amazon Bedrock\n• Titan Embeddings v2\n• Claude Sonnet 4.5"]
        Secrets["Secrets Manager\n(DB credentials)"]
    end

    UI -->|"HTTP (localhost)"| API
    API --> Pipeline
    Pipeline -->|"psycopg2\n(port 5432, public)"| Aurora
    Pipeline -->|"boto3\n(Converse API)"| Bedrock
    API -->|"boto3"| Secrets

    style Local fill:#4A6FA5,stroke:#3A5A8A,color:#fff
    style AWS fill:#C17C4E,stroke:#A0663D,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

**Characteristics:** Everything runs on your laptop. Aurora has a public endpoint but is restricted to the deployer's IP via security group (not open to the internet). No auth, no CDN. Fast to iterate — `uvicorn --reload` + Vite hot reload.

> **PoC Network Posture:** This PoC has no internet-facing endpoints. All user access is localhost-only (ports 3000/8000). Aurora's `PubliclyAccessible` flag enables direct TCP from the deployer's IP via a security-group allowlist — it does not expose the database to the open internet. There is no API Gateway, CloudFront, or load balancer deployed in PoC mode. Production architecture diagrams below show the *target* state, not the current deployment.

---

## Runtime Component Placement (PoC)

![PoC Runtime Component Placement](../images/iris_poc_runtime.png)

This diagram shows exactly where each component executes when you run the PoC locally:

```mermaid
flowchart LR
    subgraph Laptop["Developer Laptop (localhost)"]
        direction TB
        UI["React UI\n(Vite :3000)\nDashboard, Detail Views"]
        API["FastAPI Server\n(uvicorn :8000)\nAPI orchestration layer"]
        CLI["Pipeline CLI\n(uv run python -m ...)\nBatch orchestrator"]
    end

    subgraph AWS["AWS Cloud (us-west-2)"]
        direction TB
        subgraph Aurora["Aurora Serverless v2\n(Managed PostgreSQL 16)"]
            PGVector["pgvector extension\n• Pass 1 cosine similarity\n• Embedding storage\n• Invoice data"]
        end
        subgraph Bedrock["Amazon Bedrock"]
            Titan["Titan Embeddings v2\n• 1024-dim vectors\n• Called at ingestion"]
            Claude["Claude Sonnet 4.5\n• Pass 2 analysis\n• Email generation"]
        end
        Secrets["Secrets Manager\n(DB credentials)"]
    end

    UI -->|"HTTP\nlocalhost:8000"| API
    API -->|"psycopg2\nTCP 5432 (public)"| Aurora
    API -->|"boto3 HTTPS\nConverse API"| Claude
    API -->|"boto3 HTTPS"| Secrets
    CLI -->|"psycopg2\nTCP 5432"| Aurora
    CLI -->|"boto3 HTTPS"| Titan
    CLI -->|"boto3 HTTPS\nConverse API"| Claude

    style Laptop fill:#4A6FA5,stroke:#3A5A8A,color:#fff
    style Aurora fill:#5B9279,stroke:#4A7A64,color:#fff
    style Bedrock fill:#7B6B8D,stroke:#5F5570,color:#fff
    style AWS fill:#C17C4E,stroke:#A0663D,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

### Component placement table

| Component | Runs on | Address / Endpoint | Role |
|---|---|---|---|
| **React UI** | Laptop | `http://localhost:3000` | User interface — dashboard, detail views, email panel |
| **FastAPI Server** | Laptop | `http://localhost:8000` | API orchestration — thin proxy to Aurora and Bedrock |
| **Pipeline CLI** | Laptop | CLI (`uv run python -m pipeline.engine_c.orchestrator`) | Batch job — runs Pass 1 + Pass 2 for all candidate pairs |
| **Pass 1 (vector math)** | Aurora (AWS) | SQL query via pgvector | `1 - (a.embedding <=> b.embedding)` executes on the database engine |
| **Pass 2 (LLM analysis)** | Bedrock (AWS) | `bedrock.converse()` — Claude Sonnet 4.5 | Structured similarity analysis with JSON output |
| **Embeddings** | Bedrock (AWS) | `bedrock.invoke_model()` — Titan v2 | 1024-dim vectors generated at ingestion time |
| **Email generation** | Bedrock (AWS) | `bedrock.converse()` — Claude Sonnet 4.5 | Vendor clarification email drafted from analysis context |
| **Data storage** | Aurora (AWS) | PostgreSQL 16 + pgvector | Invoices, embeddings, similarity results |
| **Credentials** | Secrets Manager (AWS) | ARN-based lookup | DB username/password |

### Key insight

Your laptop is a **thin orchestration layer** — it runs the UI and coordinates API calls. All heavy compute (vector search, LLM inference, data persistence) executes in AWS. The local FastAPI server never processes invoices directly; it delegates to Aurora (for queries) and Bedrock (for AI).

---

## Production Architecture (Target)

![Production Architecture Target](../images/iris_production_target.png)

```mermaid
flowchart TD
    User["Browser"]

    subgraph CDN["CloudFront CDN"]
        CF["Static Assets\n(S3 origin, HTTPS)"]
    end

    subgraph APIGW["API Gateway (HTTP API)"]
        Auth["Cognito JWT\nAuthorizer"]
        Routes["Routes → Lambda"]
    end

    subgraph VPC["VPC (vpc-xxx)"]
        subgraph Subnets["Private Subnets (us-west-2a, 2b)"]
            Lambda["Lambda\n(FastAPI + Mangum)\n1024MB, 60s timeout\nENI in VPC"]
            Aurora2["Aurora Serverless v2\n(PostgreSQL 16 + pgvector)\n🔒 No public endpoint"]
        end

        subgraph SG["Security Group (sg-xxx)\nSelf-referencing: all traffic\nfrom same SG allowed"]
            SGNote["Lambda + Aurora + VPC Endpoints\nall share the same SG"]
        end

        subgraph Endpoints["VPC Interface Endpoints\n(private DNS enabled)"]
            BREndpoint["com.amazonaws.region.\nbedrock-runtime"]
            SMEndpoint["com.amazonaws.region.\nsecretsmanager"]
        end
    end

    subgraph Bedrock2["Amazon Bedrock"]
        Titan["Titan Embeddings v2"]
        Claude["Claude Sonnet 4.5"]
    end

    subgraph Ingest["Ingestion Pipeline"]
        S3Drop["S3 Bucket\n(invoice upload)"]
        StepFn["Step Functions\n(orchestration)"]
        IngestLambda["Ingest Lambda\n(extract → embed → store)"]
    end

    User -->|"HTTPS"| CF
    User -->|"HTTPS"| APIGW
    Auth --> Routes
    Routes --> Lambda
    Lambda -->|"port 5432\n(same SG)"| Aurora2
    Lambda -->|"HTTPS via\nVPC endpoint"| BREndpoint
    BREndpoint -->|"AWS backbone\n(no internet)"| Bedrock2
    Lambda -->|"HTTPS via\nVPC endpoint"| SMEndpoint

    S3Drop -->|"EventBridge"| StepFn
    StepFn --> IngestLambda
    IngestLambda --> Aurora2
    IngestLambda --> Titan

    style VPC fill:#4A6FA5,stroke:#3A5A8A,color:#fff
    style Subnets fill:#6B7B8F,stroke:#556575,color:#fff
    style Endpoints fill:#7B6B8D,stroke:#5F5570,color:#fff
    style SG fill:#B85C5C,stroke:#964A4A,color:#fff
    style CDN fill:#C17C4E,stroke:#A0663D,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

**Key networking decisions:**

- Lambda and Aurora share the same security group — the self-referencing rule allows DB access on port 5432
- VPC Interface Endpoints for Bedrock and Secrets Manager keep all traffic on the AWS backbone (no internet required, no NAT Gateway)
- Private DNS enabled on endpoints means `boto3` calls resolve to private IPs automatically — no code changes
- No public endpoint on Aurora — only reachable from within the VPC

**Characteristics:** No public database. All compute in private VPC. Auth via Cognito. UI served from CloudFront edge. Invoices flow in automatically via S3 → Step Functions. Same application code — different packaging.

---

## End-to-End System Architecture

### Local Development

When running locally (`python app/start_servers.py`), the Engine C pipeline executes on your laptop:

```mermaid
flowchart LR
    subgraph UI["React UI (port 3000)"]
        Dashboard["Dashboard"]
        AISimilarity["AI Similarity View"]
    end

    subgraph API["FastAPI (port 8000)"]
        Candidates["/candidates"]
        Analysis["/{id1}/{id2}"]
        Clarification["/generate-clarification"]
    end

    subgraph Pipeline["Engine C Pipeline (laptop)"]
        Pass1["Pass 1: Filter\n(pgvector Cosine)"]
        Pass2["Pass 2: Judge\n(Claude Analysis)"]
    end

    subgraph AWS["AWS Services"]
        Aurora["Aurora PostgreSQL\n+ pgvector"]
        Bedrock["Amazon Bedrock"]
        Secrets["Secrets Manager"]
    end

    Dashboard -->|useCandidates| Candidates
    AISimilarity -->|useAISimilarity| Analysis
    AISimilarity -->|useGenerateClarification| Clarification

    Candidates --> Pass1
    Analysis --> Pass1
    Analysis --> Pass2
    Clarification --> Bedrock

    Pass1 --> Aurora
    Pass2 --> Bedrock
    API --> Secrets

    style UI fill:#4A6FA5,stroke:#3A5A8A,color:#fff
    style API fill:#5B9279,stroke:#4A7A64,color:#fff
    style Pipeline fill:#7B6B8D,stroke:#5F5570,color:#fff
    style AWS fill:#C17C4E,stroke:#A0663D,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

### Deployed (Lambda + CloudFront)

![Deployed Architecture](../images/iris_deployed_architecture.png)

In production, the Engine C pipeline moves into the **Ingest Lambda** inside AWS. Two separate Lambdas handle distinct concerns:

```mermaid
flowchart LR
    subgraph Client["Browser"]
        CDN_UI["React UI\n(CloudFront CDN)"]
    end

    subgraph AWS["AWS Services"]
        subgraph Lambdas["Lambda Functions"]
            APILambda["API Lambda\n(inv-mgmt-api)\n• Dashboard queries\n• Similarity detail\n• Clarification email"]
            IngestLambda["Ingest Lambda\n(inv-mgmt-ingest)\n• Engine C Pipeline\n• Pass 1: Filter\n• Pass 2: Judge"]
        end

        APIGW["API Gateway"]
        S3["S3 Inbox"]
        EB["EventBridge"]
        Aurora["Aurora PostgreSQL\n+ pgvector"]
        Bedrock["Amazon Bedrock"]
        Secrets["Secrets Manager"]
    end

    CDN_UI -->|"HTTPS"| APIGW
    APIGW --> APILambda
    APILambda --> Aurora
    APILambda --> Bedrock
    APILambda --> Secrets

    CDN_UI -->|"presigned URL"| S3
    S3 -->|"ObjectCreated"| EB
    EB -->|"triggers"| IngestLambda
    IngestLambda --> Aurora
    IngestLambda --> Bedrock

    style Client fill:#4A6FA5,stroke:#3A5A8A,color:#fff
    style AWS fill:#C17C4E,stroke:#A0663D,color:#fff
    style Lambdas fill:#7B6B8D,stroke:#5F5570,color:#fff
    linkStyle default stroke:#4A5568,stroke-width:2px
```

| Lambda | Trigger | Responsibility |
|--------|---------|---------------|
| **inv-mgmt-api** | API Gateway (HTTP) | Serves dashboard, similarity detail, clarification email generation |
| **inv-mgmt-ingest** | S3 → EventBridge | Runs full Engine C pipeline: embed → insert → Filter (Pass 1) → Judge (Pass 2) |

> **Key distinction:** The API Lambda only *reads* pre-computed results from Aurora. It never runs the detection pipeline. The Ingest Lambda runs the pipeline asynchronously when new files land in S3.

---

## Continued in [ARCHITECTURE-2.md](ARCHITECTURE-2.md)

Detection logic, data flows, database schema, and design FAQ are in the companion document:

- [Two-Pass Detection (Filter & Judge)](ARCHITECTURE-2.md#two-pass-duplicate-detection--filter--judge) — funnel visual, cost justification, confusion matrix, threshold tuning
- [Vendor Clarification Email Flow](ARCHITECTURE-2.md#vendor-clarification-email-flow)
- [Dashboard Data Flow](ARCHITECTURE-2.md#dashboard-data-flow)
- [Cost Control Architecture](ARCHITECTURE-2.md#cost-control-architecture)
- [File-Level Architecture](ARCHITECTURE-2.md#file-level-architecture)
- [Database Schema (ER Diagram)](ARCHITECTURE-2.md#database-schema-er-diagram) — tables, indexes, useful queries
- [Design Decisions FAQ](ARCHITECTURE-2.md#design-decisions-faq) — threshold rationale, model selection, Lambda vs AgentCore
