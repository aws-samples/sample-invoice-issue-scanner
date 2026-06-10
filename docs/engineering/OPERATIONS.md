<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Operations Guide

> AWS resources, deployment, day-to-day operations, and testing procedures.

---

## AWS Resources & Access Reference

> **Sensitive values (account IDs, ARNs, credentials, URLs) are NOT stored in git.**
>
> To access the full reference with real values:
>
> ```bash
> # Generate from your local deploy outputs:
> uv run python deploy/generate_access_doc.py
> # → creates docs/engineering/ACCESS.md (gitignored)
>
> # Or pull from SSM if another team member deployed:
> uv run python deploy/sync_config.py pull
> uv run python deploy/generate_access_doc.py
> ```
>
> See `docs/engineering/ACCESS.example.md` for the template showing what fields are available.

### Resource Architecture (no secrets)

| Resource | Service | Created By |
|----------|---------|-----------|
| Aurora Serverless v2 | RDS (PostgreSQL 16 + pgvector) | `deploy/deploy_aurora.py` |
| S3 Inbox | S3 + EventBridge | `deploy/deploy_s3_inbox.py` |
| Ingest Lambda | Lambda (VPC-attached) | `deploy/deploy_s3_inbox.py` |
| API Lambda | Lambda (VPC-attached) + API Gateway | `deploy/deploy_lambda_api.py` |
| Frontend CDN | S3 + CloudFront | `deploy/deploy_frontend.py` |
| VPC Endpoints | S3 Gateway, Bedrock Interface, SecretsManager Interface | Manual / deploy scripts |
| Bedrock Models | Titan Embed v2, Claude Sonnet 4 | Model access console |

### Config Files

| File | Purpose | Committed? |
|------|---------|-----------|
| `deploy/config.example.yaml` | Template with all parameters documented | Yes |
| `deploy/config.yaml` | Your account/region/preferences (copy from example) | No (gitignored) |
| `deploy/outputs.yaml` | Auto-generated: all resource ARNs, URLs, endpoints | No (gitignored) |
| `docs/engineering/ACCESS.example.md` | Template for access reference | Yes |
| `docs/engineering/ACCESS.md` | Generated with real values | No (gitignored) |

Each deploy script also writes a per-resource JSON config (used by the application at runtime):

| File | Created By | Contains |
|------|-----------|----------|
| `deploy/aurora_config.json` | `deploy_aurora.py` | Cluster endpoint, secret ARN, port, database |
| `deploy/s3_inbox_config.json` | `deploy_s3_inbox.py` | Bucket name, prefixes, Lambda ARN, rule name |
| `deploy/lambda_api_config.json` | `deploy_lambda_api.py` | Function ARN, API Gateway URL, layer ARN |
| `deploy/frontend_config.json` | `deploy_frontend.py` | CloudFront domain, distribution ID, S3 bucket |

---

### Config Files (Local)

Deploy scripts use a YAML-based config pattern — **one input file, one output file**:

| File | Purpose | Committed? |
|------|---------|-----------|
| `deploy/config.example.yaml` | Template with all parameters documented | Yes |
| `deploy/config.yaml` | Your account/region/preferences (copy from example) | No (gitignored) |
| `deploy/outputs.yaml` | Auto-generated: all resource ARNs, URLs, endpoints | No (gitignored) |

Each script also writes a per-resource JSON config (legacy format, still used by the application at runtime):

| File | Created By | Contains |
|------|-----------|----------|
| `deploy/aurora_config.json` | `deploy_aurora.py` | Cluster endpoint, secret ARN, port, database |
| `deploy/s3_inbox_config.json` | `deploy_s3_inbox.py` | Bucket name, prefixes, Lambda ARN, rule name, VPC ID, Lambda SG |
| `deploy/lambda_api_config.json` | `deploy_lambda_api.py` | Function ARN, API Gateway URL, layer ARN |
| `deploy/frontend_config.json` | `deploy_frontend.py` | CloudFront domain, distribution ID, S3 bucket |

> **Best practice:** Edit `config.yaml` once before deploying. All scripts read from it — no hardcoded account IDs or regions in the code. After deploy, `outputs.yaml` is the single source of truth for all created resources.

---

### Deployment Notes (S3 Ingestion Pipeline)

The ingest Lambda must be deployed **in the same VPC** as Aurora. The `deploy_s3_inbox.py` script handles all of this automatically, but here's what it creates and why:

| Requirement | Why | What the script does |
|-------------|-----|---------------------|
| **psycopg2 Lambda layer** | Lambda needs `psycopg2` to connect to Aurora; `pip install` in the zip won't work (C extension) | Builds and publishes a layer with `psycopg2-binary` for Python 3.12 x86_64 |
| **VPC attachment** | Lambda must be in the same VPC as Aurora to reach it on port 5432 | Looks up Aurora's VPC/subnets and attaches Lambda to the same network |
| **Lambda security group** | Lambda needs its own SG with outbound access | Creates `inv-mgmt-ingest-lambda-sg` with allow-all egress |
| **Aurora SG ingress rule** | Aurora's SG must allow inbound 5432 from Lambda's SG | Adds an ingress rule on Aurora's SG for the Lambda SG |
| **VPC endpoints** | A VPC-attached Lambda has no internet access — needs private endpoints for AWS services | Creates: S3 Gateway endpoint, Bedrock Runtime Interface endpoint, Secrets Manager Interface endpoint |
| **IAM ENI permissions** | Lambda needs `ec2:CreateNetworkInterface` etc. to attach to VPC | Inline policy on the Lambda role with ENI permissions |
| **CORS on S3 bucket** | Browser-based presigned URL PUT uploads require CORS headers | Configures CORS allowing PUT/POST/GET from localhost:3000 and CloudFront domain |
| **Secrets Manager region** | Secret ARN region must match the SM client's region | Handler extracts region from the ARN: `secret_arn.split(":")[3]` |
| **15-min timeout** | Embedding + Pass 1 + Pass 2 for large batches can take several minutes | Sets `Timeout=900` (Lambda maximum) |

#### Deployment Notes (API Lambda)

The API Lambda (`deploy_lambda_api.py`) also needs VPC attachment and CORS — handled automatically:

| Requirement | Why | What the script does |
|-------------|-----|---------------------|
| **VPC attachment** | Lambda must reach Aurora on port 5432 | Looks up Aurora's VPC/subnets, creates `inv-mgmt-api-lambda-sg`, attaches Lambda |
| **Aurora SG ingress rule** | Aurora must allow inbound from API Lambda's SG | Adds ingress rule on Aurora's SG for the API Lambda SG |
| **IAM ENI permissions** | Lambda needs `ec2:CreateNetworkInterface` etc. to attach to VPC | Inline policy on the Lambda role with ENI permissions |
| **CORS origin** | CloudFront domain must be allowed by the API | `deploy_frontend.py` automatically sets `CORS_ORIGIN` env var on the Lambda after creating the CloudFront distribution |

#### Key architecture decision

All resources (S3, Lambda, EventBridge, VPC endpoints, Aurora, API Gateway, frontend S3) are in **us-west-2**. This avoids cross-region latency and simplifies networking.

---

### Quick CLI Commands

```bash
# Check Aurora connectivity
uv run python -c "from pipeline.config import get_db_connection_string; print(get_db_connection_string())"

# List objects in S3 inbox
aws s3 ls s3://inv-mgmt-inbox-<ACCOUNT_ID>-us-west-2/input/
aws s3 ls s3://inv-mgmt-inbox-<ACCOUNT_ID>-us-west-2/processed/

# Tail ingest Lambda logs
aws logs tail /aws/lambda/inv-mgmt-ingest --follow --region us-west-2

# Tail API Lambda logs
aws logs tail /aws/lambda/inv-mgmt-api --follow --region us-west-2

# Invoke API health check (production)
curl https://<api-gateway-id>.execute-api.us-west-2.amazonaws.com/api/health
```

---

### Teardown

**Recommended — single command removes everything:**

```bash
uv run python deploy/teardown_all.py          # Interactive (type last 4 digits of account ID)
uv run python deploy/teardown_all.py --dry    # Preview only
uv run python deploy/teardown_all.py --force  # Non-interactive (CI)
```

**Or remove resources individually (reverse order):**

```bash
uv run python deploy/deploy_frontend.py --teardown
uv run python deploy/deploy_lambda_api.py --teardown
uv run python deploy/deploy_s3_inbox.py --teardown
uv run python deploy/deploy_aurora.py --teardown
```

---

## Deployment

This project deploys incrementally — each script creates one piece of infrastructure and saves its config for the next script to read. All scripts are idempotent (safe to re-run) and support `--teardown` to remove what they created.

### AWS Resources Created

| Script | Resource | Config Output |
|---|---|---|
| `deploy/deploy_aurora.py` | Aurora Serverless v2 (PostgreSQL 16 + pgvector) + Secrets Manager | `aurora_config.json` |
| `deploy/deploy_s3_inbox.py` | S3 bucket + EventBridge + Lambda + VPC config + endpoints + psycopg2 layer | `s3_inbox_config.json` |
| `deploy/deploy_lambda_api.py` | Lambda + API Gateway + VPC Endpoints | `lambda_api_config.json` |
| `deploy/deploy_frontend.py` | S3 (static assets) + CloudFront CDN | `frontend_config.json` |

> For cost estimates, see [poc-cost-estimate.md](poc-cost-estimate.md).

### Deployment Order

```bash
# 1. Database + inbox (required for local dev)
uv run python deploy/deploy_aurora.py
uv run python deploy/deploy_s3_inbox.py

# 2. Seed data (requires Aurora)
uv run python db/seed/generate_invoices.py
uv run python db/seed/embed_and_seed.py
uv run python -m pipeline.engine_c.orchestrator

# 3. Production API (requires Aurora)
uv run python deploy/deploy_lambda_api.py

# 4. Production UI (requires API Gateway URL from step 3)
uv run python deploy/deploy_frontend.py
```

Steps 1-2 are enough for local development (`python app/start_servers.py`).
Steps 3-4 deploy the full serverless stack.

### Architecture: Local Dev vs Production

**Local development** — your laptop runs the UI and API; only Aurora + Bedrock are in AWS:

```text
Browser -> Vite (localhost:3000) -> FastAPI (localhost:8000) -> Aurora (AWS) + Bedrock (AWS)
```

**Production** — everything runs in AWS; the UI is served from a global CDN:

```text
Browser -> CloudFront CDN -> API Gateway -> Lambda (FastAPI) -> Aurora (private VPC) + Bedrock
```

**S3 inbox** — event-driven ingestion (no polling, no watcher needed):

```text
User drops JSON -> S3 input/ -> EventBridge -> Lambda (embed + insert + detect) -> Dashboard
                                                          |
                                              File moves to S3 processed/
```

For local dev without Lambda, use `scripts/watch_inbox.py` as a fallback (polls S3 every 10s).

### Promote Changes

After the initial deploy, use the promote script to push changes incrementally:

```bash
uv run python deploy/promote.py          # Auto-detect what changed
uv run python deploy/promote.py --dry    # Preview only
uv run python deploy/promote.py --all    # Force redeploy everything
```

### Teardown

**Recommended — single command removes everything:**

```bash
uv run python deploy/teardown_all.py          # Interactive (type last 4 digits of account ID)
uv run python deploy/teardown_all.py --dry    # Preview only
```

**Or remove individually (reverse order):**

```bash
uv run python deploy/deploy_frontend.py --teardown
uv run python deploy/deploy_lambda_api.py --teardown
uv run python deploy/deploy_s3_inbox.py --teardown
uv run python deploy/deploy_aurora.py --teardown     # Last (others may reference it)
```

### Live Demo Ingestion

Once `deploy_s3_inbox.py` has run, the system processes new invoices automatically — no watcher or terminal needed.

#### Option A: Upload via UI

1. Navigate to **Upload** in the top nav (`/admin/upload`)
2. Drag invoice JSON files into the drop zone (or click to browse)
3. Click **"Upload & Process"** — real-time SSE progress shows per-file status
4. View results on the Dashboard or check the **Ingest Log** page (`/admin/ingest-log`)

#### Option B: Direct S3 drop (batch / external system)

```bash
# Drop an invoice file — Lambda triggers automatically via EventBridge
aws s3 cp db/seed/sample_custom_invoices.json s3://inv-mgmt-inbox-<ACCOUNT_ID>-us-west-2/input/

# Or batch-load all test files
aws s3 cp db/seed/test_batches/ s3://inv-mgmt-inbox-<ACCOUNT_ID>-us-west-2/input/ --recursive --include "*.json"

# Monitor processing (optional)
aws logs tail /aws/lambda/inv-mgmt-ingest --follow
```

Within 10-30 seconds: file is embedded, inserted into Aurora, detection pipeline runs, and the file moves to `processed/`. Refresh the Dashboard to see flagged pairs.

#### Monitoring

- **Ingest Log page** (`/admin/ingest-log`): shows all activity with source badges (UI vs S3), timing, invoice counts, and pairs flagged
- **CloudWatch**: `aws logs tail /aws/lambda/inv-mgmt-ingest --follow`

**Local dev fallback** (if you haven't deployed the Lambda):

```bash
uv run python scripts/watch_inbox.py    # Polls S3 every 10s — same logic, runs locally
```

**Reset after demo:**

```bash
uv run python db/seed/reset_custom_invoices.py      # Remove CUSTOM-* invoices
uv run python db/seed/reset_test_invoices.py        # Remove TEST-* invoices
```

---

## Runbook

Day-to-day operations for the deployed system. Covers promoting changes, managing resources, monitoring, and threshold tuning.

> For initial setup, see [QUICKSTART.md](QUICKSTART.md).
> For architecture reference, see [ARCHITECTURE-1.md](ARCHITECTURE-1.md).
> For production migration planning, see [PRODUCTION.md](PRODUCTION.md).

---

### Promoting Code Changes

The `deploy/promote.py` script auto-detects what changed and deploys only what's needed.

```bash
uv run python deploy/promote.py          # Auto-detect and deploy
uv run python deploy/promote.py --dry    # Preview (no action)
uv run python deploy/promote.py --api    # Force API deploy
uv run python deploy/promote.py --ui     # Force UI deploy
uv run python deploy/promote.py --all    # Force both
```

**How detection works:**

| Changed files in... | Action taken |
|---|---|
| `app/ui/src/`, `app/ui/public/` | Build React -> upload S3 -> invalidate CloudFront |
| `app/api-server/`, `lambda/` | Zip code -> update Lambda function |
| `pipeline/` | Zip code -> update Lambda function (pipeline runs in Lambda) |
| `db/schema.sql`, `db/seed/` | Warning only (manual steps required) |
| `docs/`, `deploy/`, `blog/` | Nothing (not deployable code) |

**Typical promote time:** ~25 seconds (API ~10s, UI ~15s)

---

### Retrieve Deployed URLs

```bash
uv run python -c "import json; c=json.load(open('deploy/frontend_config.json')); print(f'UI:  {c[\"url\"]}'); print(f'API: {c[\"api_url\"]}')"
```

Or check config files:

- `deploy/frontend_config.json` -> `url`, `cloudfront_domain`, `distribution_id`
- `deploy/lambda_api_config.json` -> `api_url`, `function_name`, `function_arn`
- `deploy/aurora_config.json` -> `cluster_endpoint`, `secret_arn`

---

### Aurora Management

**Pause cluster (saves cost when not demoing):**

```bash
aws rds stop-db-cluster --db-cluster-identifier inv-mgmt-cluster --region us-west-2
```

**Resume cluster:**

```bash
aws rds start-db-cluster --db-cluster-identifier inv-mgmt-cluster --region us-west-2
```

> Resume takes ~2-3 minutes. The API will return 500s until Aurora is available.

**Check cluster status:**

```bash
aws rds describe-db-clusters --db-cluster-identifier inv-mgmt-cluster --region us-west-2 --query "DBClusters[0].Status" --output text
```

---

### Querying the Database (AWS Console)

Use the **RDS Query Editor** in the AWS Console -- no client installation required.

#### Connection Steps

1. AWS Console -> Amazon RDS -> Query Editor (left sidebar)
2. Region: **us-west-2** (Oregon)
3. Fill in the connection form:

| Field | Value |
|---|---|
| **Database instance** | `inv-mgmt-cluster` |
| **Database username** | Choose **"Connect with a Secrets Manager ARN"** |
| **Secret ARN** | Paste the **full ARN** (not just the name) |
| **Database name** | `invoices` |

**Get the Secret ARN:**

```bash
uv run python -c "import json; print(json.load(open('deploy/aurora_config.json'))['secret_arn'])"
```

> **Important:** The Secret ARN field requires the full ARN string (e.g. `arn:aws:secretsmanager:us-west-2:123456789012:secret:inv-mgmt-db-creds-AbCdEf`), not just the secret name.

#### Prerequisite

The cluster must have `EnableHttpEndpoint = True`. If the Query Editor shows "HTTP endpoint not enabled":

```bash
aws rds modify-db-cluster --db-cluster-identifier inv-mgmt-cluster --enable-http-endpoint --region us-west-2
```

> For useful SQL queries, see [ARCHITECTURE-2.md > Useful Queries](ARCHITECTURE-2.md#useful-queries).

---

### CloudFront Cache Management

**Invalidate cache (after manual S3 upload or if stale content appears):**

```bash
aws cloudfront create-invalidation --distribution-id $(uv run python -c "import json; print(json.load(open('deploy/frontend_config.json'))['distribution_id'])") --paths "/*"
```

> The `promote.py` script does this automatically after UI deploys.

---

### Lambda Monitoring

**View recent logs:**

```bash
aws logs filter-log-events --log-group-name "/aws/lambda/inv-mgmt-api" --region us-west-2 --limit 20 --query "events[].message" --output text
```

**Check function status:**

```bash
aws lambda get-function-configuration --function-name inv-mgmt-api --region us-west-2 --query "{State:State,LastUpdate:LastUpdateStatus,Memory:MemorySize,Timeout:Timeout}" --output table
```

**Invoke directly (bypass API Gateway):**

```bash
aws lambda invoke --function-name inv-mgmt-api --region us-west-2 --payload '{"requestContext":{"http":{"method":"GET","path":"/api/health"}},"rawPath":"/api/health","headers":{}}' /tmp/out.json && cat /tmp/out.json
```

---

### Threshold Tuning

All tunable parameters are in `pipeline/pipeline_config.json`:

```json
{
  "thresholds": {
    "pass1_cosine": 0.50,
    "pass2_ai_score": 0.85,
    "lookback_days": 365
  }
}
```

#### Pass 1 Cosine Threshold (`pass1_cosine`)

Controls which pairs get sent to Claude for full analysis.

| Value | Behavior | Use when |
|---|---|---|
| 0.50 | Highest recall — catches paraphrased duplicates | Default. A 59% embedding pair was 92% actual (see ARCHITECTURE-2.md Design Decisions) |
| 0.55 | Moderate recall, slightly fewer pairs reach Claude | After tuning, if volume is manageable |
| 0.65 | Lower recall, fewer false positives | Customer has high volume and accepts missing ~15-20% of paraphrased duplicates |

**How to tune:** Start at 0.50. The cost of a missed duplicate (full invoice amount) far exceeds extra Claude calls (cents per pair). Only raise if Claude call volume becomes a concern — and tune other levers first (lookback window, date proximity). See [ARCHITECTURE-2.md](ARCHITECTURE-2.md#q-why-is-the-pass-1-embedding-threshold-set-to-050-instead-of-a-higher-value-like-070) for full rationale.

#### Pass 2 AI Score Threshold (`pass2_ai_score`)

Controls which Claude-scored pairs appear as "FLAG_FOR_REVIEW" in the dashboard.

| Value | Behavior |
|---|---|
| 0.85 | Only high-confidence duplicates shown (default) |
| 0.70 | Include "NEEDS_CLARIFICATION" items too |

#### Lookback Days

| Value | Context |
|---|---|
| 365 | PoC with synthetic data (data is from mid-2025) |
| 90 | Production (compare against last 90 days only) |

**After changing thresholds:** Promote to production with `uv run python deploy/promote.py` (pipeline changes trigger API redeploy).

---

### Secret Rotation

The DB credentials are in Secrets Manager. To rotate:

1. Update the secret value in the AWS Console (Secrets Manager -> `inv-mgmt-db-creds`)
2. The Lambda will pick up new credentials on next cold start
3. Force a cold start: `aws lambda update-function-configuration --function-name inv-mgmt-api --description "force-restart-$(date +%s)" --region us-west-2`

---

### Reseeding the Database

If you regenerate synthetic data or want fresh embeddings:

```bash
# Generate new invoices
uv run python db/seed/generate_invoices.py

# Embed and insert (truncates existing data first)
uv run python db/seed/embed_and_seed.py

# Re-run the pipeline to populate similarity_results
uv run python -m pipeline.engine_c.orchestrator
```

---

### Common Issues

| Symptom | Likely cause | Fix |
|---|---|---|
| API returns 500 | Aurora is paused or Lambda lost VPC connectivity | Resume Aurora, check SG rules |
| Dashboard shows 0 AI matches | `lookback_days` too short for the data | Set to 365 for PoC synthetic data |
| Promote script says "no changes" | Files are uncommitted (outside git tracking) | Commit changes first, or use `--all` |
| Cold start is slow (>5s) | Lambda VPC ENI initialization | Normal on first call after idle period |
| CloudFront shows old UI | Cache not invalidated | Run `promote.py --ui` or manual invalidation |

---

## Testing the Upload & Ingestion Flow

Step-by-step instructions for loading, testing, and resetting invoice data through the detection pipeline.

---

### Prerequisites

- Full system running (Path B in [QUICKSTART.md](QUICKSTART.md)) — Aurora + Bedrock active
- API server running: `python app/start_servers.py` (starts both API on :8000 and UI on :3000)
- S3 inbox deployed: `uv run python deploy/deploy_s3_inbox.py` (creates `deploy/s3_inbox_config.json`)
- Bucket: `inv-mgmt-inbox-<ACCOUNT_ID>-us-west-2`

---

### Step 1: Reset / Clean — Retain Only Original Seeded Data

Remove all `TEST-*` invoices, their similarity results, and batch tracking entries while preserving the original seeded dataset.

```bash
# Preview what will be deleted (safe — no changes made)
uv run python db/seed/reset_test_invoices.py --dry-run

# Execute the reset — removes TEST-* invoices + similarity_results
uv run python db/seed/reset_test_invoices.py

# Full reset including ingest_log and batch tracking tables
uv run python db/seed/reset_test_invoices.py --include-log
```

**What gets deleted:**
| Data | Prefix/Table | Preserved |
|------|-------------|-----------|
| TEST-* invoices | `invoices` table | All non-TEST rows (original CUSTOM-*, seeded data) |
| Related AI analysis | `similarity_results` table | Pairs not involving TEST-* invoices |
| Upload batch tracking | `ingest_batches`, `ingest_batch_files` | Only with `--include-log` |
| Ingestion activity log | `ingest_log` | Only with `--include-log` |

**To also reset CUSTOM-* invoices** (the demo samples):
```bash
uv run python db/seed/reset_custom_invoices.py
```

---

### Step 2: Load via UI Upload (Interactive — 4-6 Files)

Use the Upload page to simulate an operator uploading invoice files through the browser.

#### 2a. Navigate to Upload

1. Open the app at `http://localhost:3000`
2. Click **Upload** in the top navigation bar (admin section)
3. You'll see the drop zone: "Drop invoice JSON files here"

#### 2b. Select Files

1. Open the folder `db/seed/test_batches/` in your file explorer
2. Pick 4–5 batch files to upload (suggested combo for varied scores):
   - `batch_refrigeration.json` — 6 invoices (has a 90%+ exact dupe pair)
   - `batch_plumbing_hvac.json` — 6 invoices (has plumbing dupe + HVAC PM pair)
   - `batch_electrical_fire.json` — 4 invoices (electrical panel dupe)
   - `batch_building_services.json` — 6 invoices (roofing, grease trap, elevator PM pairs)
3. Drag all selected files into the drop zone (or click and multi-select)

#### 2c. Upload and Monitor

1. Verify the file list shows all files as valid (green check)
2. Click **"Upload & Process N files"**
3. Watch the progress:
   - **Uploading to S3** — files go to `s3://bucket/input/{batch_id}/`
   - **Processing** — SSE stream shows per-step progress:
     - Embedding → Inserted → Pass 1 → Pass 2 → Complete
   - **Results** — "N pairs flagged" summary appears
4. Click **"View Dashboard →"** to see new flagged pairs

#### 2d. Verify on Dashboard

- New candidate pairs should appear with varying scores
- Click into any pair to see the AI similarity analysis
- High-score pairs (90%+): TEST-001/002, TEST-007/008, TEST-019/020

---

### Step 3: Batch Load via S3 (Direct Drop — All Files)

Simulate a production batch upload where an external system dumps invoice files directly into the S3 inbox.

#### 3a. Upload All Batch Files to S3

```bash
# Upload all test batch files to S3 input/ prefix
aws s3 cp db/seed/test_batches/ s3://inv-mgmt-inbox-<ACCOUNT_ID>-us-west-2/input/ --recursive --include "*.json"
```

To find your bucket name:
```bash
cat deploy/s3_inbox_config.json | python -c "import sys,json; print(json.load(sys.stdin)['bucket_name'])"
```

Full command with bucket lookup:
```bash
BUCKET=$(python -c "import json; print(json.loads(open('deploy/s3_inbox_config.json').read())['bucket_name'])")
aws s3 cp db/seed/test_batches/ s3://$BUCKET/input/ --recursive --include "*.json"
```

#### 3b. What Happens Automatically

1. Each `.json` file landing in `input/` triggers an EventBridge event
2. EventBridge invokes the `inv-mgmt-ingest` Lambda for each file
3. Lambda processes each file:
   - Embeds invoice descriptions → Inserts into Aurora → Pass 1 → Pass 2
   - Writes to `ingest_log` table with timing and results
   - Moves file from `input/` to `processed/`

#### 3c. Monitor Processing

**Option A — CloudWatch Logs:**
```bash
aws logs tail /aws/lambda/inv-mgmt-ingest --follow
```

**Option B — Ingest Log page:**
1. Navigate to **Ingest Log** in the top navigation
2. Watch entries appear with source badge "S3" (vs "UI" for upload-page entries)
3. Each file shows: invoice count, pairs flagged, processing duration

**Option C — Check S3 processed folder:**
```bash
aws s3 ls s3://$BUCKET/processed/
```

#### 3d. Verify Results

```bash
# Quick check — count invoices and flagged pairs in Aurora
uv run python -c "
import json, boto3, psycopg2, sys
sys.path.insert(0, '.')
from pipeline.config import load_aurora_config
config = load_aurora_config()
sm = boto3.client('secretsmanager', region_name=config['region'])
secret = json.loads(sm.get_secret_value(SecretId=config['secret_arn'])['SecretString'])
conn = psycopg2.connect(host=config['cluster_endpoint'], port=config['port'],
    dbname=config['database'], user=secret['username'], password=secret['password'], sslmode='require')
cur = conn.cursor()
cur.execute(\"SELECT count(*) FROM invoices WHERE invoice_id LIKE 'TEST-%'\")
print(f'TEST invoices in DB: {cur.fetchone()[0]}')
cur.execute(\"SELECT count(*) FROM similarity_results WHERE invoice_id_1 LIKE 'TEST-%' OR invoice_id_2 LIKE 'TEST-%'\")
print(f'Similarity results: {cur.fetchone()[0]}')
conn.close()
"
```

---

### Step 4: Load All 30 Invoices Directly (No S3, CLI Only)

For quick testing without S3, load the full 30-invoice file directly via the seed script:

```bash
uv run python db/seed/load_custom_invoices.py --file db/seed/test_upload_invoices.json
```

This embeds and inserts all 30 invoices, then runs the detection pipeline locally. Results appear on the Dashboard immediately.

---

### Repeat Testing Cycle

```bash
# 1. Clean slate
uv run python db/seed/reset_test_invoices.py --include-log

# 2. Load data (pick one method):
#    a) UI upload — drag files from db/seed/test_batches/ into /admin/upload
#    b) S3 batch — aws s3 cp db/seed/test_batches/ s3://$BUCKET/input/ --recursive
#    c) Direct — uv run python db/seed/load_custom_invoices.py --file db/seed/test_upload_invoices.json

# 3. Verify on Dashboard — check flagged pairs at varying scores
# 4. Clean up when done
uv run python db/seed/reset_test_invoices.py --include-log
```

---

### Expected Similarity Pairs

After loading all 30 invoices, the pipeline should produce these pairs:

| Pair | Type | Expected Score | Why |
|------|------|---------------|-----|
| TEST-001 / TEST-002 | Exact dupe | 90%+ | Same freezer work, reworded and rebilled |
| TEST-007 / TEST-008 | Exact dupe | 90%+ | Same plumbing job, different invoice number |
| TEST-019 / TEST-020 | Exact dupe | 90%+ | Same panel upgrade, submitted twice |
| TEST-003 / TEST-004 | Related work | 70–85% | Same freezer, different components |
| TEST-009 / TEST-010 | Similar PM | 70–85% | Adjacent RTUs, same maintenance tasks |
| TEST-013 / TEST-014 | Similar scope | 70–85% | Same roof, same repair type |
| TEST-021 / TEST-022 | Follow-up | 70–85% | Sprinkler inspection + follow-up repairs |
| TEST-027 / TEST-028 | Recurring | 70–85% | Monthly janitorial — nearly identical |
| TEST-029 / TEST-030 | Recurring | 70–85% | Monthly landscaping — nearly identical |
| TEST-005 / TEST-006 | Same vendor | 50–65% | Different equipment at same site |
| TEST-011 / TEST-012 | Same model | 50–65% | Same compressor job, different RTU |
| TEST-015 / TEST-016 | Similar service | 55–70% | Grease trap — scheduled vs emergency |
| TEST-023 / TEST-024 | Same project | 55–70% | Painting — different floors, same spec |
| TEST-017 / TEST-018 | Monthly PM | 45–55% | Elevator PM — month apart, same work |
| TEST-025 / TEST-026 | Adjacent area | 45–55% | Parking lot repairs, different sections |

> **Note:** Actual scores will vary based on embedding similarity (Pass 1) and Claude's holistic analysis (Pass 2). The ranges above are estimates — the interesting insight is how pairs with ~50% embedding similarity can score 85%+ on Claude's structured analysis.

---

### Test Data Files Reference

| Path | Contents | Use for |
|------|----------|---------|
| `db/seed/test_upload_invoices.json` | All 30 invoices in one file | Direct load via CLI |
| `db/seed/test_batches/batch_refrigeration.json` | 6 invoices (TEST-001 to 006) | UI upload or S3 drop |
| `db/seed/test_batches/batch_plumbing_hvac.json` | 6 invoices (TEST-007 to 012) | UI upload or S3 drop |
| `db/seed/test_batches/batch_building_services.json` | 6 invoices (TEST-013 to 018) | UI upload or S3 drop |
| `db/seed/test_batches/batch_electrical_fire.json` | 4 invoices (TEST-019 to 022) | UI upload or S3 drop |
| `db/seed/test_batches/batch_painting_grounds.json` | 8 invoices (TEST-023 to 030) | UI upload or S3 drop |
| `db/seed/reset_test_invoices.py` | Reset script | Clean TEST-* data between runs |
