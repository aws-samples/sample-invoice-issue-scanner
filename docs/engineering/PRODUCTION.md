<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# PoC to Production

> Migration planning, production hardening, and customer handoff options.
>
> **AI Role Clarification:** This system uses AI to *flag* potential duplicate invoices for human review. No automated payment decisions, approvals, or rejections are made by the AI. All AI-generated similarity scores and recommendations require validation by qualified personnel before any business action is taken. The system is a decision-support tool — not a decision-making tool.

---

## Deployed URLs & Resources

| Resource | URL / Identifier |
|---|---|
| **Frontend (UI)** | *(from `deploy/frontend_config.json` after deploy)* |
| **API (Gateway)** | *(from `deploy/lambda_api_config.json` after deploy)* |
| **Aurora Cluster** | `inv-mgmt-cluster.cluster-<CLUSTER_ID>.us-west-2.rds.amazonaws.com:5432` |
| **Aurora Database** | `invoices` |
| **Lambda Function** | `inv-mgmt-api` (1024MB, 60s timeout) |
| **Lambda Layer** | `inv-mgmt-api-deps` (FastAPI, Mangum, psycopg2) |
| **S3 Bucket (frontend)** | `inv-mgmt-frontend-<ACCOUNT_ID>` |
| **S3 Bucket (inbox)** | `inv-mgmt-inbox-<ACCOUNT_ID>-us-west-2` |
| **IAM Role** | `inv-mgmt-api-lambda-role` |
| **Secret ARN** | `arn:aws:secretsmanager:us-west-2:<ACCOUNT_ID>:secret:inv-mgmt-db-creds-<SUFFIX>` |
| **Region** | `us-west-2` |

> **Retrieve URLs programmatically:**
>
> ```bash
> uv run python -c "import json; c=json.load(open('deploy/frontend_config.json')); print(f'UI:  {c[\"url\"]}'); print(f'API: {c[\"api_url\"]}')"
> ```

---

## What the PoC Proves

| Validated | Evidence |
|-----------|----------|
| Two-pass detection works | Cosine similarity (Pass 1) + Claude structured analysis (Pass 2) catches planted duplicates with zero false negatives |
| Cost is controllable | 5 Claude calls + 20 embedding calls per pipeline run — predictable and tunable |
| Latency is acceptable | Full pipeline completes in <30s for 20 invoices |
| Architecture scales | pgvector handles similarity search at DB level; Bedrock handles LLM inference on-demand |
| UI is functional | Dashboard, review queue, upload, AI analysis — all working end-to-end |

---

## Quick Reference — What's Ready vs. What Changes

**Already production-ready (no changes):**

- Pipeline config externalized (`pipeline_config.json`) — tune per customer without code changes
- Two-pass architecture and cost control logic
- Database schema + pgvector indexes
- Bedrock API calls (same SDK, same models)

**What needs to change:**

| Concern | PoC (now) | Production |
|---|---|---|
| **API hosting** | FastAPI on your laptop | ECS/Fargate or Lambda (behind API Gateway) |
| **UI hosting** | Vite dev server | `npm run build` → S3 + CloudFront |
| **Network** | Aurora public endpoint (SG locked to deployer IP only) | Private VPC subnet, API in same VPC |
| **Auth** | None | Cognito or corporate SSO in front of both UI and API |
| **Invoice ingestion** | Seed script (one-time) | Event-driven — S3 upload or ERP webhook triggers embedding + insert |
| **Pipeline trigger** | On-demand (user clicks) | Scheduled batch (nightly) + on-demand for new invoices |
| **Secrets** | `aurora_config.json` on disk | IAM role with Secrets Manager access, no local files |
| **Observability** | Print statements | CloudWatch logs + X-Ray tracing on Bedrock calls |

**The key architectural decision:** how invoices enter the system. Right now you seed them manually. In production you need an ingestion flow that:

1. Receives invoice (from ERP, S3 drop, API)
2. Calls Titan to generate embedding
3. Inserts into Aurora
4. Optionally triggers Pass 1+2 immediately

Everything else is deployment packaging — the code logic stays the same.

---

## Architecture Shift

```
PoC (current):
  Developer machine → Aurora (public endpoint, SG: deployer IP only) + Bedrock

Production (target):
  CloudFront → API Gateway → Lambda (private VPC) → Aurora (private subnet)
                                  ↓
                            Bedrock (via VPC endpoint or NAT)
```

---

## 1. Network & Security

| Area | PoC | Production | Action Required |
|---|---|---|---|
| Aurora accessibility | Public endpoint, SG restricted to deployer IP on port 5432 | Private subnet, no public endpoint | Move to private subnet group; set `PubliclyAccessible=False` |
| Security group | Single SG, dev IP on 5432 | Dedicated SG allowing only Lambda SG on 5432 | Create `sg-aurora-inv-mgmt` with inbound from `sg-lambda-inv-mgmt` only |
| API access | Direct HTTP from localhost | API Gateway with Cognito JWT authorizer | Deploy API Gateway REST API with Lambda proxy integration |
| Secrets | Secrets Manager (plain access) | Secrets Manager + Lambda IAM role scoped to secret ARN | Restrict `secretsmanager:GetSecretValue` to specific ARN |
| TLS | Aurora `sslmode=require` | Same + API Gateway enforces HTTPS, HSTS headers on CloudFront | No code change for Aurora; configure CloudFront response headers |
| VPC endpoints | Already deployed (Bedrock, Secrets Manager, S3 Gateway) | Same — ensure all Lambda subnets/AZs are covered | Verify existing endpoints cover all subnets |
| WAF | None | AWS WAF on API Gateway (rate limiting, IP reputation) | Attach WAF WebACL to API Gateway stage |

### Security Group Layout

```
sg-aurora-inv-mgmt:
  Inbound: TCP 5432 from sg-lambda-inv-mgmt

sg-lambda-inv-mgmt:
  Outbound: TCP 5432 to sg-aurora-inv-mgmt
  Outbound: TCP 443 to Bedrock VPC endpoint
  Outbound: TCP 443 to Secrets Manager VPC endpoint
```

---

## 2. Compute (FastAPI → Lambda)

| Area | PoC | Production | Action Required |
|---|---|---|---|
| Runtime | `uvicorn` on dev machine | Lambda + `serverless-http` wrapper | Wrap FastAPI app with `serverless_http.make_handler(app)` |
| Entry point | `app/api-server/main.py` | `lambda/handler.py` importing same app | Create handler file, package as zip or container |
| Cold start | N/A | Lambda in VPC has ~2-5s cold start | Use provisioned concurrency (1-2) for demo responsiveness |
| Timeout | Unlimited | 30s default (API Gateway) | Set Lambda timeout to 60s (Pass 2 Claude calls take ~5s) |
| Memory | Unlimited | 512MB minimum (psycopg2 + boto3) | Configure 1024MB for faster execution |
| Connection pooling | `SimpleConnectionPool` + threading lock | RDS Proxy (manages connections across Lambda invocations) | Deploy RDS Proxy in front of Aurora |
| Environment vars | Config file + Secrets Manager call | Lambda env vars: `AURORA_SECRET_ARN`, `AWS_REGION` | Move config to env vars; remove file-based config |

### Lambda packaging

```
lambda/
  handler.py          ← serverless-http wrapper
  requirements.txt    ← fastapi, psycopg2-binary, boto3 (already in Lambda runtime)
  pipeline/           ← symlink or copy of pipeline/ module
```

Or use a **container-based Lambda** (recommended for this project):
```dockerfile
FROM public.ecr.aws/lambda/python:3.12
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY pipeline/ pipeline/
COPY app/api-server/ app/
COPY lambda/handler.py .
CMD ["handler.lambda_handler"]
```

---

## 3. Database

| Area | PoC | Production | Action Required |
|---|---|---|---|
| Subnet | Default (public) | Dedicated private subnet group | Create `inv-mgmt-db-subnet-group` in private subnets |
| ACU range | 0.5–2.0 | 0.5–4.0 (auto-scales with load) | Update `ServerlessV2ScalingConfiguration` |
| Backup | None (PoC) | Automated backups, 7-day retention | Enable `BackupRetentionPeriod=7` |
| Deletion protection | Off | On | Set `DeletionProtection=True` |
| Multi-AZ | Single instance | Writer + reader (for failover) | Add reader instance |
| RDS Proxy | Not used | Required (Lambda connection management) | Deploy RDS Proxy with IAM auth |
| Monitoring | None | Enhanced monitoring + Performance Insights | Enable on instance creation |
| Encryption | AWS-managed key | Customer-managed KMS key (if compliance requires) | Create KMS key, specify in cluster creation |

### RDS Proxy configuration

```python
# deploy/deploy_rds_proxy.py
rds.create_db_proxy(
    DBProxyName="inv-mgmt-proxy",
    EngineFamily="POSTGRESQL",
    Auth=[{
        "AuthScheme": "SECRETS",
        "SecretArn": secret_arn,
        "IAMAuth": "REQUIRED",
    }],
    VpcSubnetIds=private_subnet_ids,
    VpcSecurityGroupIds=[sg_lambda_id],
)
```

---

## 4. Frontend Hosting

| Area | PoC | Production | Action Required |
|---|---|---|---|
| Serving | Vite dev server (localhost:3000) | CloudFront + S3 (static site) | `npm run build` → upload `dist/` to S3 |
| Domain | localhost | `invoices.<customer-domain>.com` | Route 53 alias to CloudFront distribution |
| Auth | None | Cognito Hosted UI → JWT tokens on every API call | Add Cognito auth flow to React app |
| API URL | `http://localhost:8000` | `https://api.invoices.<domain>/` (API Gateway custom domain) | Update `api/client.ts` baseURL via env var |
| Cache | None | CloudFront caches static assets (HTML/JS/CSS) | Set cache policies per path pattern |
| CSP headers | None | Content-Security-Policy via CloudFront response headers | Create response headers policy |

### Build and deploy

```bash
# Build
cd app/ui && npm run build

# Upload to S3
aws s3 sync dist/ s3://inv-mgmt-frontend-<account-id>/ --delete

# Invalidate CloudFront cache
aws cloudfront create-invalidation --distribution-id <dist-id> --paths "/*"
```

---

## 5. Authentication & Authorization

| Area | PoC | Production | Action Required |
|---|---|---|---|
| User auth | None | Cognito User Pool with email/password | Create user pool + app client |
| API auth | Open | API Gateway Cognito authorizer (JWT validation) | Attach authorizer to all API routes |
| Role-based access | None | Cognito groups: `approver`, `admin` | Create groups, assign users |
| Frontend auth | None | `@aws-amplify/auth` or custom hook with Cognito tokens | Add login page + token refresh logic |
| Service auth (Lambda → Aurora) | Password from Secrets Manager | IAM auth via RDS Proxy | Lambda role gets `rds-db:connect` permission |

---

## 6. Data Ingestion (Stage 0 Pipeline)

| Area | PoC | Production | Action Required |
|---|---|---|---|
| Data source | Hardcoded JSON / synthetic generator | AP/ERP system (CSV/SFTP export or API) | Build ingestion Lambda for customer's format |
| Trigger | Manual (`python db/seed/embed_and_seed.py`) | EventBridge Scheduler (daily 6:00 AM) | Create scheduled rule |
| Orchestration | Single script | Step Functions Express workflow | Define state machine: ingest → enrich → embed → detect |
| PDF extraction | Pre-extracted text | Amazon Textract | Add Textract step in pipeline |
| Error handling | Script crashes | Quality gate → manual review queue | Implement confidence scoring + routing |
| Idempotency | `ON CONFLICT DO UPDATE` | Same + deduplication on `invoice_num + vendor` | Already handled by schema unique constraints |

### Step Functions state machine (high-level)

```
StartExecution
  → IngestFromSource (Lambda)
  → NormalizeAndExtract (Lambda)
  → GenerateEmbeddings (Lambda, batch Bedrock calls)
  → QualityGate (Lambda, routes failures to review queue)
  → RunEngineA (Lambda, keyword scan)
  → RunEngineB (Lambda, structured match)
  → RunEngineC (Lambda, AI similarity — Pass 1 + Pass 2)
  → GenerateErrorReport (Lambda)
  → NotifyDashboard (EventBridge → UI refresh)
End
```

---

## 7. Bedrock Model Access

| Area | PoC | Production | Action Required |
|---|---|---|---|
| Model | `us.anthropic.claude-sonnet-4-6-20260515-v1:0` | Same or Opus 4.6 (via inference profile) for higher accuracy | Enable model access in target account |
| Embeddings | `amazon.titan-embed-text-v2:0` (on-demand) | Same (on-demand is fine at 150 inv/day) | No change needed |
| Access | Direct from dev machine | Lambda with VPC endpoint to Bedrock | Create `com.amazonaws.<region>.bedrock-runtime` interface endpoint |
| Rate limits | Default (on-demand) | Monitor `ThrottlingException`; batch mode smooths demand spikes | Add CloudWatch alarm on throttle count |
| Cost control | None | Set Bedrock budget alarm (choose threshold based on expected volume) | CloudWatch billing alarm |

---

## 8. Observability

| Area | PoC | Production | Action Required |
|---|---|---|---|
| Logging | `print()` to console | CloudWatch Logs (structured JSON) | Replace prints with `structlog` or Python `logging` to JSON |
| Metrics | None | Custom CloudWatch metrics: pairs_analyzed, pass1_candidates, pass2_flagged | Emit via `boto3.client('cloudwatch').put_metric_data()` |
| Tracing | None | X-Ray tracing on Lambda + API Gateway | Enable active tracing on Lambda |
| Dashboards | None | CloudWatch dashboard: pipeline health, latency, cost | Create dashboard with key widgets |
| Alarms | None | Pipeline failure, high Pass 2 cost, Aurora CPU | Create SNS topic + CloudWatch alarms |
| Audit trail | None | DynamoDB or Aurora table: who approved/rejected what, when | Add `audit_log` table, write on every action |

### Key metrics to track

| Metric | Dimension | Alarm threshold |
|---|---|---|
| `PipelineExecutionTime` | Stage | > 5 minutes |
| `Pass1CandidateCount` | Daily | Spike > 3x average |
| `Pass2AnalysisCost` | Daily | Spike above baseline (set threshold per environment) |
| `EmbeddingFailures` | Daily | > 0 |
| `QualityGateFailRate` | Daily | > 15% |

---

## 9. CI/CD & Infrastructure as Code

| Area | PoC | Production | Action Required |
|---|---|---|---|
| Infra provisioning | `deploy/deploy_aurora.py` (boto3) | AWS CDK or Terraform | Convert boto3 scripts to CDK stacks |
| App deployment | Manual | CodePipeline: GitHub → CodeBuild → Lambda deploy | Create pipeline |
| Frontend deployment | Manual | CodePipeline: build → S3 sync → CloudFront invalidation | Create pipeline |
| Environment separation | Single account | dev / staging / prod accounts (or at minimum, separate stacks) | Use CDK `stage` parameter |
| Testing in CI | None | pytest (unit) + integration tests against dev Aurora | Add test stage in pipeline |

---

## 10. Data Privacy & Compliance

| Area | PoC | Production | Action Required |
|---|---|---|---|
| PII handling | None expected | Validate: vendor contacts, site addresses are not sensitive PII | Customer confirmation needed |
| Data residency | us-west-2 | Confirm region meets customer compliance requirements | Customer confirmation needed |
| Retention | All data kept | Define retention policy (90-day active, archive to S3 Glacier) | Add TTL or scheduled cleanup Lambda |
| Bedrock data usage | Bedrock does not train on data | Document this for compliance team | Include in security documentation |
| Access logging | None | CloudTrail for all API calls, S3 access logging | Enable CloudTrail (likely already on) |
| Encryption | Aurora default (AES-256, AWS key) | Customer-managed KMS key if required | Customer confirmation needed |

---

## 11. Performance & Scaling

| Area | PoC | Production | Action Required |
|---|---|---|---|
| Invoice volume | 20 (static seed data) | ~150/day (per customer estimate) | Aurora 0.5-4 ACU handles this easily |
| Embedding throughput | Sequential | Batch (10 concurrent Bedrock calls) | Add `asyncio.gather()` in embed script |
| Pass 2 throughput | Sequential | Parallel (up to 5 concurrent Claude calls) | Add concurrency in orchestrator |
| API latency | ~200ms (cached), ~5s (live Pass 2) | Cache all results; Pass 2 runs in batch pipeline, not on-demand | Move Pass 2 to Step Functions; API only reads cache |
| HNSW index | Default (m=16, ef=64) | Tune based on corpus size: m=32, ef=128 for >10K invoices | Monitor recall vs. latency |

---

## 12. Cost Optimization

> See [poc-cost-estimate.md](poc-cost-estimate.md) for the full cost breakdown.

### Current Cost Profile

> Pricing effective as of **June 2026** — verify at [Amazon Bedrock Pricing](https://aws.amazon.com/bedrock/pricing/) before quoting to customers. For actual dollar amounts, see [PRIVATE/pricing/poc-cost-estimate.md](../../PRIVATE/pricing/poc-cost-estimate.md).

| Step | Model | Calls/run | Relative Cost |
|------|-------|-----------|---------------|
| Embedding | Titan v2 (1024-dim) | 150/day | Negligible |
| Pass 2 | Claude Sonnet 4.6 | ~15-30/day | Dominant (95%+ of Bedrock spend) |

Sonnet is the primary cost driver. Embeddings are negligible.

### Right-Sizing Options

| Task | Current Model | Downgrade Candidate | Savings | Tradeoff |
|------|---------------|---------------------|---------|----------|
| Pass 2 (analysis) | Sonnet 4.6 | Haiku 4.5 | ~3x | May miss subtle near-duplicates |
| Pass 2 (analysis) | Sonnet 4.6 | Opus 4.6 (upgrade) | 1.7x more expensive | Best reasoning on ambiguous cases |
| Email generation | Sonnet 4.6 | Haiku 4.5 | ~3x | Formulaic task — Haiku is fine |
| Embedding | Titan v2 1024-dim | Titan v2 512-dim | 50% storage | Minor recall loss at high thresholds |

### Recommended: Tiered Model Architecture

```text
Pass 1: Titan v2 cosine similarity (cheap, fast, high recall)
    ↓ candidates above threshold
Pass 2a: Haiku — fast triage (flag/dismiss with confidence score)
    ↓ only pairs where Haiku confidence < 0.80
Pass 2b: Sonnet — deep analysis on ambiguous cases only
```

Result: Sonnet only sees the hard cases (10-20% of candidates). **80%+ LLM cost reduction** while maintaining quality on edge cases.

### Evaluation Framework (Required Before Downgrading)

1. **Build a golden set** — 50-100 invoice pairs with human-labeled ground truth (TRUE duplicate, SIMILAR but legitimate, UNRELATED)
2. **Run each candidate model** with the same prompt
3. **Measure** against thresholds: decision agreement with Sonnet >= 95%, precision >= 90%, recall >= 95%, p95 latency < 10s
4. **Decision rule:** Agreement >= 95% → use cheaper model. 85-95% → cheaper + escalate low-confidence to Sonnet. < 85% → stay with Sonnet.

### Cost Drivers (Production, 150 invoices/day)

| Resource | Cost Driver | Notes |
|----------|-------------|-------|
| Aurora Serverless v2 | ACU-hours (scales with load) | Dominant — auto-pause nights/weekends to reduce |
| Bedrock — Claude (Sonnet) | Per-invocation (input + output tokens) | Largest Bedrock cost — tiered models reduce this |
| VPC Endpoints | Per-endpoint-hour + data processed | Runs 24/7 — second largest fixed cost |
| Bedrock — Titan Embed | Per-invocation (input tokens) | Negligible at this volume |
| Lambda / API Gateway / CloudFront | Requests + duration | Minimal |

### Cost Reduction Levers

| Action | Impact | Effort |
|--------|--------|--------|
| Aurora auto-pause (nights/weekends) | Significant reduction in Aurora cost | Config change |
| Tiered models (Haiku + Sonnet escalation) | Major reduction in Bedrock cost | Eval framework + code change |
| Batch processing (nightly vs. real-time) | On-demand pricing, ~50% savings via Bedrock batch inference | Architecture decision |
| Reduce embedding dimension (1024 → 512) | Halves vector storage + query cost | Config change + re-embed |
| Raise Pass 1 threshold (0.50 → 0.65) | Fewer LLM calls per run | Config change (risk: missed subtle dupes) |

### Batch Inference for Pass 2 (Recommended)

Bedrock supports **batch inference** — submit all Pass 2 prompts as a batch job instead of invoking Claude on-demand per pair. This is a natural fit for the IRIS pipeline because invoices arrive in batches (file uploads, nightly ERP exports) and Pass 1 filtering produces a known set of candidate pairs before any LLM call is made.

**How it works:**

```text
Invoices arrive (batch of N)
    → Pass 1: pgvector cosine filtering (instant, in Aurora)
    → Candidate pairs identified (e.g., 15 pairs)
    → Submit all 15 pairs as a single Bedrock batch job
    → Batch completes asynchronously (minutes to hours)
    → Results written to similarity_results table
    → Dashboard shows flagged pairs
```

**Cost impact:** Bedrock batch inference is priced at ~50% of on-demand rates. Since Pass 2 (Claude) is the dominant cost driver (95%+ of Bedrock spend), running it in batch mode cuts the largest line item in half.

| Mode | Cost per 1K input tokens | Use when |
|------|--------------------------|----------|
| On-demand | Full price | Real-time re-analysis (user clicks "re-run") |
| Batch | ~50% of on-demand | Scheduled pipeline runs, bulk ingestion |

**Why this works for IRIS:**

- Invoices are not time-critical — a 30-minute delay between upload and flagging is acceptable for AP workflows
- Pass 1 (vector filtering) still runs immediately, so obviously-clean invoices are cleared in seconds
- Only the ambiguous candidates (the ones needing Claude) wait for the batch window
- The dashboard already reads from pre-computed results — no UX change needed

**Implementation:**

1. After Pass 1 produces candidate pairs, write them to a JSONL file in S3
2. Submit via `bedrock.create_model_invocation_job()` with the batch input S3 path
3. Poll or use EventBridge to detect batch completion
4. Parse batch output and write results to `similarity_results`

**Hybrid approach:** Run batch for scheduled pipeline executions (nightly, bulk upload). Keep on-demand for the "re-run analysis" button in the UI where a user expects immediate results.

---

## 13. Migration Checklist

### Phase 1: Infrastructure

- [ ] Create dedicated VPC with public + private subnets
- [ ] Move Aurora to private subnet group
- [ ] Deploy RDS Proxy with IAM auth
- [ ] Create VPC endpoints (Bedrock, Secrets Manager)
- [ ] Create Lambda security group
- [ ] Deploy Cognito User Pool + app client
- [ ] Create API Gateway with Cognito authorizer

### Phase 2: Application

- [ ] Package FastAPI as Lambda (container or zip)
- [ ] Wire Lambda to VPC, RDS Proxy, Bedrock endpoint
- [ ] Update `pipeline/config.py` to read from env vars instead of files
- [ ] Replace `SimpleConnectionPool` with single connection per invocation (Lambda)
- [ ] Build React app (`npm run build`)
- [ ] Deploy to S3 + CloudFront
- [ ] Update API client baseURL to API Gateway endpoint
- [ ] Add Cognito auth flow to frontend

### Phase 3: Pipeline

- [ ] Build ingestion Lambda for customer's data source (CSV/SFTP/API)
- [ ] Create Step Functions state machine
- [ ] Add EventBridge Scheduler (daily trigger)
- [ ] Implement quality gate with manual review routing
- [ ] Add Textract for PDF extraction (if needed)
- [ ] Test full pipeline end-to-end with real data format

### Phase 4: Observability & Hardening

- [ ] Add structured logging (JSON to CloudWatch)
- [ ] Create CloudWatch dashboard
- [ ] Set up alarms (pipeline failure, cost, latency)
- [ ] Enable X-Ray tracing
- [ ] Add audit log table
- [ ] Run security review (IAM policies, SG rules, encryption)
- [ ] Load test with 500 invoices to validate scaling

### Phase 5: Go-Live

- [ ] Customer UAT with real invoice data
- [ ] Tune thresholds based on false positive rate (PoC default: Pass 1: 0.50, Pass 2: 0.85)
- [ ] Set up CI/CD pipeline
- [ ] Document runbook for operations team
- [ ] Hand off to customer engineering team
- [ ] Monitor first week of production usage

---

## Handoff Options

How to get this system running in a customer's AWS account. Covers trade-offs between scripted, IaC, and one-click approaches.

> For step-by-step manual setup, see [QUICKSTART.md](QUICKSTART.md).
> For architecture reference, see [ARCHITECTURE-1.md](ARCHITECTURE-1.md).
> For day-to-day operations after deploy, see [OPERATIONS.md](OPERATIONS.md).

---

### Option Comparison

| Approach | Customer Effort | Tooling Required | Best For | Iteration Speed |
|---|---|---|---|---|
| **boto3 scripts** (current) | Run 3 Python commands | Python + AWS CLI + uv | SA-guided deployment, 1-2 accounts | Fastest for developer |
| **CloudFormation template** | Click "Launch Stack" in README | None (AWS Console only) | Self-service, non-developer stakeholders | Slow to author, fast to consume |
| **CDK** | Install CDK + Node + bootstrap | CDK CLI + Node.js | Customer plans to extend/maintain long-term | Good for teams |
| **Terraform** | Install TF + provider config | Terraform CLI + HCL knowledge | Multi-account, multi-region, existing TF shops | Good for infra teams |
| **SAM** | Install SAM CLI | SAM CLI | Lambda-heavy apps | Good for serverless teams |

---

### Recommended: CloudFormation + boto3 Scripts (Hybrid)

**Keep both.** They serve different audiences:

| Audience | Tool | Why |
|---|---|---|
| **You (SA iterating)** | boto3 scripts in `deploy/` | Fast to modify, easy to debug, no compilation step |
| **Customer (self-service)** | CloudFormation template | Zero tooling, one-click, repeatable across accounts |

#### How it works

1. You iterate locally with `deploy/deploy_aurora.py`, `deploy/deploy_lambda_api.py`, etc.
2. When ready to hand off, customer uses `deploy/cloudformation.yaml` via the AWS Console
3. CloudFormation provisions all resources in one stack (Aurora, Lambda, API Gateway, S3, CloudFront)
4. Customer seeds data using a provided script (or you pre-seed during a guided session)

---

### Why NOT the others (for a PoC)

#### CDK

- Adds Node.js + CDK CLI + CDK bootstrap as prerequisites
- Customer needs to understand constructs, stacks, and synth/deploy workflow
- Overkill for a system the customer won't modify at the infrastructure level
- **When to use:** Customer has an existing CDK codebase and wants to integrate this PoC into their IaC

#### Terraform

- Requires Terraform CLI installation + state backend configuration
- State file management (S3 + DynamoDB lock table) is a conversation you don't want during a demo
- Provider versioning can cause drift if customer's TF version differs
- **When to use:** Customer's platform team already uses Terraform and wants to own the infra

#### SAM

- Good for Lambda + API Gateway, but doesn't cover Aurora + VPC + CloudFront cleanly
- Requires SAM CLI installation
- Less portable than raw CloudFormation
- **When to use:** Customer is already a SAM shop and only needs the Lambda portion

---

### CloudFormation Template Details

**Location:** `deploy/cloudformation.yaml`

#### What it provisions

| Resource | Type | Configuration |
|---|---|---|
| Aurora Serverless v2 | `AWS::RDS::DBCluster` | PostgreSQL 16, 0.5-2 ACU, pgvector enabled |
| Aurora Writer Instance | `AWS::RDS::DBInstance` | db.serverless class |
| Secrets Manager Secret | `AWS::SecretsManager::Secret` | Auto-generated DB credentials |
| Lambda Function | `AWS::Lambda::Function` | Python 3.12, 1024 MB, 60s timeout |
| Lambda Layer | `AWS::Lambda::LayerVersion` | FastAPI + Mangum + psycopg2 (Linux) |
| IAM Role | `AWS::IAM::Role` | Bedrock + Secrets Manager + VPC access |
| API Gateway HTTP API | `AWS::ApiGatewayV2::Api` | Lambda proxy integration |
| S3 Bucket | `AWS::S3::Bucket` | Static website hosting |
| CloudFront Distribution | `AWS::CloudFront::Distribution` | OAC + SPA routing |
| VPC Endpoints (x2) | `AWS::EC2::VPCEndpoint` | Bedrock Runtime + Secrets Manager |
| Security Group | `AWS::EC2::SecurityGroup` | Self-referencing (Lambda + Aurora + endpoints) |

#### Parameters (customer provides)

| Parameter | Description | Default |
|---|---|---|
| `VpcId` | Existing VPC to deploy into | *Required* |
| `SubnetIds` | Private subnets (2+ AZs) | *Required* |
| `DatabaseName` | PostgreSQL database name | `invoices` |
| `MinACU` | Aurora minimum capacity | `0.5` |
| `MaxACU` | Aurora maximum capacity | `2` |

#### Customer deployment steps

1. Open the CloudFormation "Launch Stack" link in the README
2. Fill in VPC ID and subnet IDs
3. Click "Create Stack" (takes ~10 minutes)
4. Note the Outputs: API URL, CloudFront URL, Secret ARN
5. Seed data: run the provided seeding script against the Aurora cluster

#### Limitations vs. boto3 scripts

| Feature | boto3 scripts | CloudFormation |
|---|---|---|
| Lambda code packaging | Automatic (zips at deploy time) | Requires pre-built zip in S3 |
| UI build | Automatic (npm build + upload) | Requires pre-built dist in S3 |
| Schema creation + seeding | Automatic | Separate post-deploy step |
| Iteration speed | Instant (run script again) | 5-10 min stack update |

---

### Post-Deploy Steps (All Options)

Regardless of which deployment method is used, these steps always require manual execution:

1. **Apply database schema:** `psql` or RDS Query Editor to run `db/schema.sql`
2. **Generate and seed data:** `uv run python db/seed/generate_invoices.py && uv run python db/seed/embed_and_seed.py`
3. **Run pipeline:** `uv run python -m pipeline.engine_c.orchestrator`

These cannot be automated in CloudFormation because they require:

- Bedrock API calls (embedding generation)
- Network access to Aurora (from a machine with credentials)
- Python runtime with project dependencies

---

### Decision Framework

```text
Is the customer technical (has Python + AWS CLI)?
├── YES → Use boto3 scripts (fastest, most flexible)
│         Walk them through it in a 30-min session
│
└── NO → Does their platform team manage infra?
          ├── YES → Ask: CDK or Terraform? Match their stack.
          │
          └── NO → Use CloudFormation template
                    They click a link, fill in 2 params, done.
```

---

## Summary

| Dimension | PoC Status | Production Effort |
|-----------|------------|-------------------|
| Core detection logic | Done — reuse as-is | None |
| Database schema + indexes | Done — reuse as-is | None |
| Pipeline config externalization | Done — tune per customer | None |
| UI (dashboard, review, upload) | Done — deploy to CloudFront | Minimal (add auth) |
| Authentication | Not started | Medium (Cognito setup) |
| Network hardening | Not started | Medium (private VPC, RDS Proxy) |
| Data ingestion | PoC uses file upload | Medium-High (customer-specific) |
| CI/CD | Not started | Medium (CodePipeline or GitHub Actions) |
| Observability | Not started | Medium (CloudWatch + X-Ray) |
| Model optimization | Not started | Low-Medium (eval framework) |
| Cost optimization | Partially done (caching) | Low (tiered models after eval) |
