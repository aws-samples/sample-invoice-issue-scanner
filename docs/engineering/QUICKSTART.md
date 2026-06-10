<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Quickstart — Run the PoC

Step-by-step instructions to get the Invoice Review System running. Choose the path that fits your goal:

| Path | AWS Required | Time | Use case |
|---|---|---|---|
| **A. Prototype only** | No | 2 min | Explore the UI, run a demo with static data |
| **B. Full system** | Yes | 15 min | Live detection pipeline with Amazon Bedrock + Amazon Aurora |

---

## Prerequisites (both paths)

| Tool | Version | macOS | Windows | Linux |
|---|---|---|---|---|
| Python | 3.12+ | `brew install python@3.12` | [python.org installer](https://www.python.org/downloads/) | `sudo apt install python3.12` |
| Node.js | 22+ | `brew install node@22` | [nodejs.org installer](https://nodejs.org/) | `curl -fsSL https://deb.nodesource.com/setup_22.x \| sudo bash -` |
| uv | latest | `brew install uv` | `powershell -c "irm https://astral.sh/uv/install.ps1 \| iex"` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |

**Or use mise** (reads `.mise.toml` and installs everything in one command):

```bash
mise install       # Installs Python 3.12, Node 22, uv
mise activate      # Activates project-local versions in your shell
```

Verify:

```bash
python --version   # 3.12+
node --version     # 22+
uv --version       # any
```

---

## Path A: Prototype (No AWS)

```text
┌──────── Your Laptop Only ────────┐
│                                   │
│  React UI (localhost:3000)        │
│       ↓ HTTP                      │
│  Express API (localhost:8000)     │
│       ↓                           │
│  Static JSON files (no DB)        │
│                                   │
└───────────────────────────────────┘
```

The `prototype/` folder is a self-contained demo UI with static JSON data. No cloud credentials needed.

### Steps

```bash
# Clone and enter the project
git clone <repo-url>
cd inv-mgmt

# Install frontend + backend dependencies
cd prototype/ui && npm install
cd ../api-server && npm install
cd ..

# Start both servers
python start_servers.py
```

### Application Login

The demo UI requires a username and password. Credentials are set via environment variables in `app/ui/.env`:

```env
VITE_DEMO_USERNAME=admin
VITE_DEMO_PASSWORD=<your-password>
```

> **Note:** Work with the admin to obtain the seeded password for this demo. The `.env` file is gitignored and must be configured locally.

### Verify

- UI: <http://localhost:3000>
- API: <http://localhost:8000>

### Run the demo

Follow [demo-script.md](../demo/demo-script.md) for a guided walkthrough covering:

1. Dashboard overview (5 detection rules, flagged counts)
2. Invoice detail with keyword highlighting (Rules 1, 3)
3. Side-by-side duplicate comparison (Rules 2, 4)
4. AI Similarity analysis with Claude-generated explanation (Rule 5)
5. Vendor clarification email generation
6. Pipeline admin & review queue
7. Historical search

### Pages available

| Page | Route | Description |
|---|---|---|
| Dashboard | `/dashboard` | Summary cards + sortable error report table |
| Invoice Detail | `/invoice/:id` | Single invoice with keyword highlighting |
| Side-by-Side | `/compare/:id1/:id2` | Duplicate pair comparison |
| AI Similarity | `/ai-similarity/:id1/:id2` | AI analysis with score + explanation |
| Upload | `/admin/upload` | Drag-and-drop invoice upload with real-time SSE progress |
| Ingest Log | `/admin/ingest-log` | All ingestion activity (UI uploads + S3 drops) with timing |
| Pipeline Admin | `/admin` | Pipeline health + run history |
| Review Queue | `/admin/review` | Manual review queue for failures |
| Historical Search | `/search` | Search 90-day invoice archive |

### Stop

`Ctrl+C` in the terminal, or `python prototype/kill_ports.py` to free ports 3000/8000.

---

## Path B: Full System (AWS)

```text
┌────── Your Laptop ──────┐         ┌──────────── AWS (us-west-2) ─────────────────┐
│                          │         │                                               │
│  React UI (:3000)        │         │  CloudFront ── S3 (frontend)                  │
│       ↓                  │         │                                               │
│  FastAPI (:8000) ───────────────────→ API Gateway → API Lambda → Aurora (pgvector) │
│       │                  │         │                                  ↕             │
│  Pipeline CLI ──────────────────────→ Ingest Lambda → Bedrock (Titan + Claude)     │
│                          │         │                                               │
│                          │         │  S3 Inbox → EventBridge → Ingest Lambda       │
│                          │         │  Secrets Manager (DB creds)                   │
│                          │         │  VPC Endpoints (Bedrock, SM)                  │
└──────────────────────────┘         └───────────────────────────────────────────────┘
```

Runs the live two-pass detection pipeline: pgvector embeddings (Pass 1) + Claude Sonnet 4.5 analysis (Pass 2) against a real Aurora database.

### Additional prerequisites

| Requirement | Details |
|---|---|
| **AWS CLI** | Configured with credentials (`aws configure`) |
| **AWS Account** | `us-west-2` region with permissions for: Amazon RDS, AWS Secrets Manager, Amazon Bedrock, AWS Lambda, Amazon API Gateway, Amazon S3, Amazon CloudFront, Amazon EC2, AWS IAM |
| **Amazon Bedrock models** | Enable in [Amazon Bedrock Console](https://console.aws.amazon.com/bedrock/): **Amazon Titan Embeddings v2** (`amazon.titan-embed-text-v2:0`) + **Claude Sonnet 4.5** (`us.anthropic.claude-sonnet-4-5-20250929-v1:0`) |

### Step 1: Install dependencies

```bash
git clone <repo-url>
cd inv-mgmt

uv sync                                    # Python deps (from uv.lock)
cd app/ui && npm install && cd ../..       # React/Vite/Tailwind deps
```

### Step 2: Create your deployment config

```bash
cp deploy/config.example.yaml deploy/config.yaml
```

Edit `deploy/config.yaml` with your values:

```yaml
aws:
  account_id: "123456789012"    # Your 12-digit AWS account ID
  region: "us-west-2"           # Target region for all resources
  profile: "default"            # AWS CLI profile
```

All deploy scripts read from this file. After deployment, resource outputs (ARNs, URLs, endpoints) are written to `deploy/outputs.yaml`.

> Both `config.yaml` and `outputs.yaml` are gitignored — they contain account-specific data. The committed `config.example.yaml` serves as the template.

### Step 3: Choose your scenario

| Scenario | Who | What to do |
|----------|-----|-----------|
| **A. Same AWS account** (team member joining existing deployment) | Another dev on the same account already deployed | Pull config from SSM, add your IP |
| **B. New AWS account** (customer or new environment) | First time deploying in a fresh account | Run all deploy scripts from scratch |

---

#### Scenario A: Same AWS account (joining existing deployment)

```text
┌──────── Already Deployed (by a teammate) ────────┐
│                                                    │
│  Aurora ──── Secrets Manager                       │
│  S3 Inbox ── Ingest Lambda ── EventBridge          │
│  API Lambda ── API Gateway                         │
│  S3 Frontend ── CloudFront                         │
│                                                    │
└────────────────────────────────────────────────────┘
         ↑
   You just pull configs from SSM + add your IP
```

Someone on your team already deployed the AWS resources. You just need their config and network access.

**Prerequisites:**

- AWS CLI configured with credentials for the **same account** (e.g., `aws sts get-caller-identity` shows the shared account ID)
- IAM permissions: `ssm:GetParameter`, `ec2:AuthorizeSecurityGroupIngress`

**Steps:**

```bash
# 1. Clone the repo and install dependencies
git clone <repo-url>
cd inv-mgmt
uv sync
cd app/ui && npm install && cd ../..

# 2. Create your local config (only need aws section — resources already exist)
cp deploy/config.example.yaml deploy/config.yaml
# Edit deploy/config.yaml → set aws.account_id, aws.region, aws.profile

# 3. Pull deploy configs from SSM Parameter Store (no re-deploy needed)
uv run python deploy/sync_config.py pull

# 4. Verify configs were pulled (should show all 4 config files)
uv run python deploy/sync_config.py status

# 5. Add your laptop's IP to Aurora security group (port 5432)
uv run python deploy/deploy_aurora.py   # Idempotent — detects existing cluster, just adds your IP

# 6. Generate your local access reference (URLs, credentials, console links)
uv run python deploy/generate_access_doc.py
# → creates docs/engineering/ACCESS.md (gitignored — your personal reference)
```

**What you now have:**

| File | Contains |
|------|----------|
| `deploy/aurora_config.json` | DB endpoint, secret ARN |
| `deploy/s3_inbox_config.json` | S3 bucket, Lambda ARN |
| `deploy/lambda_api_config.json` | API Gateway URL |
| `deploy/frontend_config.json` | CloudFront URL |
| `docs/engineering/ACCESS.md` | Full reference with login credentials, console links |

That's it — skip to Step 4 (Generate and seed data) or Step 6 (Start the application) if data is already seeded.

---

#### Scenario B: New AWS account (fresh deployment)

```text
┌──────── What You're Building ────────────────────────────────────────────┐
│                                                                           │
│  Step 1: Aurora Serverless v2 (PostgreSQL + pgvector)                     │
│           + Secrets Manager (DB credentials)                              │
│           + Security group (your IP → port 5432)                          │
│                                                                           │
│  Step 2: S3 Inbox Bucket                                                  │
│           + Ingest Lambda (embed + insert + detect)                       │
│           + EventBridge rule (input/*.json → Lambda)                      │
│           + VPC endpoints (Bedrock, Secrets Manager, S3)                  │
│                                                                           │
│  Step 3: API Lambda (FastAPI — dashboard, review queue, AI endpoints)     │
│           + API Gateway (HTTP API, public URL)                            │
│                                                                           │
│  Step 4: S3 Frontend Bucket                                               │
│           + CloudFront CDN (serves React UI)                              │
│           + CORS update on S3 Inbox (allow uploads from CDN domain)       │
│                                                                           │
└───────────────────────────────────────────────────────────────────────────┘

Data flow after deployment:

  Browser → CloudFront (UI) → API Gateway → API Lambda → Aurora
                                                ↓
  Browser → S3 presigned upload → EventBridge → Ingest Lambda → Bedrock + Aurora
```

You're deploying for the first time — either as the initial deployer on a shared account, or a customer standing up their own environment.

**Prerequisites:**

- AWS CLI configured with credentials for the target account
- `deploy/config.yaml` filled in with your account ID, region, and preferences (Step 2 above)
- IAM permissions: Amazon RDS, Amazon EC2, AWS Lambda, Amazon S3, Amazon EventBridge, AWS IAM, AWS Secrets Manager, AWS SSM, Amazon Bedrock
- Amazon Bedrock model access enabled: **Amazon Titan Embeddings v2** + **Claude Sonnet 4.5** (see [Amazon Bedrock Console](https://console.aws.amazon.com/bedrock/))

**Steps:**

```bash
# 1. Deploy Aurora Serverless v2 (PostgreSQL 16 + pgvector) — takes 5-8 min
#    Creates: cluster, secret, adds your IP to SG, syncs config to SSM
uv run python deploy/deploy_aurora.py

# 2. Deploy S3 inbox + INGEST Lambda — takes 2-3 min
#    This Lambda processes uploaded invoices (embed + insert + detect).
#    Creates: S3 bucket (EventBridge notifications enabled), EventBridge rule
#    (triggers on input/*.json Object Created), Ingest Lambda (VPC-attached),
#    VPC endpoints, psycopg2 layer, SG rules, syncs to SSM.
#    Note: EventBridge setup is bundled into this script — no separate step needed.
uv run python deploy/deploy_s3_inbox.py

# 3. Deploy API Lambda + API Gateway — takes 1-2 min
#    This is a SEPARATE Lambda that serves the FastAPI app (dashboard, health,
#    review queue, AI similarity endpoints) — different from the Ingest Lambda above.
#    Creates: API Lambda (VPC-attached), API Gateway HTTP API, IAM role
uv run python deploy/deploy_lambda_api.py

# 4. Deploy Frontend (S3 + CloudFront) — takes 5-10 min
#    Creates: S3 bucket, CloudFront distribution, sets CORS on API Lambda
uv run python deploy/deploy_frontend.py

# 5. (Optional) Verify configs and outputs
uv run python deploy/sync_config.py status
cat deploy/outputs.yaml
```

```bash
# 6. Generate your access reference (URLs, credentials, console links)
uv run python deploy/generate_access_doc.py
# → creates docs/engineering/ACCESS.md with all endpoints, ARNs, and login details
```

After deploy:

- All resource ARNs and URLs are written to `deploy/outputs.yaml`
- Configs are automatically pushed to SSM Parameter Store
- `docs/engineering/ACCESS.md` has your complete reference (gitignored)
- Other developers on the same account can now onboard via **Scenario A**

---

#### What each scenario gives you

```text
Scenario A (pull):                    Scenario B (deploy):
  SSM -> local config files             boto3 -> create AWS resources
  + add your IP to Aurora SG            + generate config files
  = ready in ~30 seconds                + push configs to SSM
                                        = ready in ~10 minutes
```

**What this creates:**

- Aurora Serverless v2 cluster (public endpoint, SG locked to deployer IP)
- Secrets Manager secret with DB credentials
- S3 bucket (`input/` + `processed/` prefixes) with CORS for browser uploads
- Lambda function (VPC-attached, same VPC as Aurora) with psycopg2 layer
- Lambda security group + Aurora SG ingress rule (port 5432)
- VPC endpoints: Amazon S3 Gateway, Amazon Bedrock Runtime Interface, AWS Secrets Manager Interface (must cover ALL Lambda subnets/AZs)
- EventBridge rule triggering Lambda on `input/*.json` Object Created events
- IAM role with Amazon S3, Amazon Bedrock, AWS Secrets Manager, Amazon RDS, and Amazon VPC networking permissions
- Config files: `deploy/aurora_config.json`, `deploy/s3_inbox_config.json`

> **Important:** `deploy_aurora.py` must run first — `deploy_s3_inbox.py` reads `aurora_config.json` to discover the VPC, subnets, and security groups.

### Step 4: Generate and seed data

```bash
# Generate ~20 synthetic HVAC invoices with planted near-duplicates
uv run python db/seed/generate_invoices.py

# Embed descriptions via Amazon Bedrock (Amazon Titan) and insert into Amazon Aurora
uv run python db/seed/embed_and_seed.py
```

### Step 5: Run the detection pipeline

```bash
uv run python -m pipeline.engine_c.orchestrator
```

This runs:

1. **Pass 1** — pgvector cosine similarity finds candidate pairs (threshold >= 0.50)
2. **Pass 2** — Claude Sonnet 4.5 analyzes surviving pairs with structured JSON output

Results are written to the `similarity_results` table.

### Step 6: Start the application

```bash
python app/start_servers.py
```

- UI: <http://localhost:3000>
- API: <http://localhost:8000>

**Verify:** Dashboard shows flagged invoices. Click an AI Similarity row to see Claude's structured analysis (overview, similarities, differences, conclusion).

### Where does each component run?

```text
┌──────────── Your Laptop ─────────────┐       ┌────────── AWS (us-west-2) ──────────┐
│                                       │       │                                      │
│  React UI (localhost:3000)            │       │  Aurora Serverless v2                 │
│       ↓ HTTP                          │ TCP   │    • pgvector Pass 1 (SQL math)      │
│  FastAPI (localhost:8000) ────────────────5432──→  • Invoice + embedding storage      │
│       │                               │       │                                      │
│       │ boto3 (HTTPS) ──────────────────────────→ Bedrock                            │
│       │                               │       │    • Titan Embed v2 (ingestion)      │
│  Pipeline CLI (uv run ...)            │       │    • Claude Sonnet 4.5 (Pass 2)      │
│       │ boto3 + psycopg2 ───────────────────────→  • Claude Sonnet 4.5 (email gen)   │
│                                       │       │                                      │
│                                       │       │  Secrets Manager (DB credentials)    │
└───────────────────────────────────────┘       └──────────────────────────────────────┘
```

| Component | Runs on | What it does |
|---|---|---|
| React UI | Laptop (:3000) | User interface — dashboard, detail views, email panel |
| FastAPI Server | Laptop (:8000) | Thin orchestration — proxies queries to Amazon Aurora and Amazon Bedrock |
| Pipeline CLI | Laptop (batch) | Runs Pass 1 + Pass 2 for all candidate pairs |
| Pass 1 (cosine) | Amazon Aurora (AWS) | Vector math executes inside PostgreSQL via pgvector |
| Pass 2 (LLM) | Amazon Bedrock (AWS) | Claude Sonnet 4.5 structured analysis |
| Embeddings | Amazon Bedrock (AWS) | Amazon Titan v2 generates 1024-dim vectors at ingestion |
| Email generation | Amazon Bedrock (AWS) | Claude Sonnet 4.5 drafts vendor clarification emails |

Your laptop is a **thin orchestration layer**. All heavy compute (vector search, LLM inference, data persistence) runs in AWS.

For the full architecture diagram with Mermaid visuals, see [ARCHITECTURE-1.md](ARCHITECTURE-1.md#runtime-component-placement-poc).

---

## Adding test invoices (live demo)

### Option 1: UI Upload (recommended for demos)

1. Open the app → **Upload** in the top nav (`/admin/upload`)
2. Drag and drop JSON files from `db/seed/test_batches/` into the drop zone
3. Watch real-time progress: Upload → Embedding → Inserted → Vector Scan → AI Review → Complete
4. Check results on the **Dashboard** or **Ingest Log** page

#### Upload flow (what happens behind the scenes)

```mermaid
sequenceDiagram
    participant Browser
    participant API as API Lambda
    participant S3 as S3 Inbox
    participant EB as EventBridge
    participant Ingest as Ingest Lambda
    participant Bedrock
    participant Aurora

    Browser->>API: POST /ingest/presign {filenames}
    API-->>Browser: Presigned PUT URLs + batch_id

    Browser->>S3: PUT files to s3://inbox/input/batch_xxx/
    Note over S3: Files land in input/ prefix

    Browser->>API: POST /ingest/{batch_id}/start

    S3->>EB: Object Created event (input/*.json)
    EB->>Ingest: Trigger Lambda

    Ingest->>S3: Read JSON from input/
    Ingest->>Bedrock: Generate embeddings (Titan v2)
    Ingest->>Aurora: INSERT invoices + vectors

    Note over Ingest: Vector Scan (Pass 1)
    Ingest->>Aurora: pgvector cosine similarity query

    Note over Ingest: AI Review (Pass 2)
    Ingest->>Bedrock: Claude analyzes candidate pairs
    Ingest->>Aurora: Write similarity_results

    Ingest->>S3: Move file → s3://inbox/processed/
    Ingest->>Aurora: Update batch status → complete

    Browser->>API: GET /ingest/{batch_id}/status (polling)
    API-->>Browser: Progress updates (per-step counts)
```

Test files included in the repo:

| File | Invoices | Expected Flags |
|------|----------|---------------|
| `db/seed/test_batches/batch_refrigeration.json` | 6 | 4 pairs flagged |
| `db/seed/test_batches/batch_building_services.json` | 6 | 3 pairs flagged |
| `db/seed/test_batches/batch_electrical_fire.json` | 4 | 2 pairs flagged |
| `db/seed/test_batches/batch_plumbing_hvac.json` | 6 | 0–3 pairs flagged |

### Option 2: S3 inbox (event-driven, no UI needed)

Drop a JSON file into S3 — Lambda processes it automatically in 10-30 seconds:

```bash
aws s3 cp db/seed/test_batches/batch_refrigeration.json s3://<your-inbox-bucket>/input/
```

Monitor processing:

```bash
aws logs tail /aws/lambda/inv-mgmt-ingest --follow
```

### Option 3: CLI script (quick testing)

```bash
uv run python db/seed/load_custom_invoices.py --file db/seed/sample_custom_invoices.json
```

### Adding your own custom invoices

Copy `db/seed/sample_custom_invoices.json` as a template:

```bash
cp db/seed/sample_custom_invoices.json db/seed/my_invoices.json
# Edit my_invoices.json with your data...
uv run python db/seed/load_custom_invoices.py --file db/seed/my_invoices.json
```

**Key fields for detection:**

| Field | Why it matters |
|---|---|
| `invoice_id` | Must be unique. Use a prefix (e.g., `MY-001`) so you can reset by prefix later |
| `vendor_normalized` | Invoices are only compared within the same vendor |
| `site_id` | Invoices are only compared within the same site |
| `description_cleaned` | This text gets embedded and compared — write it like a real service description |
| `gl_codes_distinct` | Must contain "Maintenance Expense" or "HVAC" to enter the AI pipeline |
| `keyword_tags` | Set `has_keyword_issue: true` to trigger Rule 1, `has_keyword_revised: true` for Rule 3 |

**Tip:** To test duplicate detection, add two invoices with the same vendor + site but slightly different wording in `description_cleaned` (e.g., same repair described by two different technicians).

### Reset after demo

```bash
uv run python db/seed/reset_test_invoices.py              # Removes all TEST-* invoices
uv run python db/seed/reset_custom_invoices.py            # Removes all CUSTOM-* invoices
uv run python db/seed/reset_custom_invoices.py --prefix MY-  # Removes a custom prefix
```

This restores the database to the original 20 seeded `INV-*` invoices. Safe to run repeatedly.

---

## Production deployment (optional)

After local dev is working, deploy as a fully serverless stack:

### Deploy the API (Lambda + API Gateway)

```bash
uv run python deploy/deploy_lambda_api.py
```

**What it does:**

1. Packages application code into `deploy/function.zip`
2. Packages dependencies (FastAPI, Mangum, psycopg2) into a Lambda Layer
3. Creates an IAM role with Amazon Bedrock + AWS Secrets Manager permissions
4. Creates a Lambda function (Python 3.12, 1024MB, 60s timeout, VPC-attached)
5. Creates an HTTP API Gateway with Lambda proxy integration
6. Saves config to `deploy/lambda_api_config.json`

> First call takes ~2-3s (Lambda cold start + VPC ENI attachment). Subsequent warm calls are ~0.5s.

### Deploy the UI (S3 + CloudFront)

```bash
uv run python deploy/deploy_frontend.py
```

The script auto-detects the API URL from `deploy/lambda_api_config.json`. Or pass it explicitly:

```bash
uv run python deploy/deploy_frontend.py --api-url https://<api-id>.execute-api.us-west-2.amazonaws.com
```

**What it does:**

1. Writes `.env.production` with the API URL for Vite
2. Runs `npm install` + `npm run build` (produces `dist/`)
3. Creates an S3 bucket with OAC (Origin Access Control)
4. Uploads build artifacts with cache headers (immutable for JS/CSS, no-cache for HTML)
5. Creates a CloudFront distribution with SPA routing (403 -> `/index.html`)
6. Saves config to `deploy/frontend_config.json`

> CloudFront takes 5-10 minutes to fully deploy on first creation. Subsequent updates only need a cache invalidation (~30 seconds).

### Retrieve deployed URLs

```bash
uv run python -c "import json; c=json.load(open('deploy/frontend_config.json')); print(f'UI:  {c[\"url\"]}'); print(f'API: {c[\"api_url\"]}')"
```

### Promote changes after initial deploy

```bash
uv run python deploy/promote.py          # Auto-detect and deploy changes
uv run python deploy/promote.py --dry    # Preview what would be deployed
uv run python deploy/promote.py --api    # Force API only
uv run python deploy/promote.py --ui     # Force UI only
```

---

## Teardown

### Option A: Full teardown (recommended)

A single script removes **all** project resources from the account configured in `deploy/config.yaml`:

```bash
# Preview what will be deleted (no changes made)
uv run python deploy/teardown_all.py --dry

# Interactive teardown (prompts for confirmation — type last 4 digits of account ID)
uv run python deploy/teardown_all.py

# Non-interactive (CI/automation)
uv run python deploy/teardown_all.py --force
```

This removes resources in dependency order:

1. CloudFront distribution + S3 frontend bucket
2. API Gateway + API Lambda + Lambda layers
3. S3 inbox bucket + Ingest Lambda + EventBridge rules
4. VPC endpoints (Amazon S3 Gateway, Amazon Bedrock Interface, AWS Secrets Manager Interface)
5. Lambda security group
6. Aurora Serverless v2 cluster + instances
7. Secrets Manager secret (DB credentials)
8. SSM parameters (`/inv-mgmt/config/*`)
9. IAM roles and inline policies
10. Local config files (`*_config.json`, `outputs.yaml`)

> `deploy/config.yaml` is preserved — you can re-deploy to the same account anytime.

### Option B: Individual teardown (selective)

Remove specific resources one at a time:

```bash
# Remove Lambda API + API Gateway
uv run python deploy/deploy_lambda_api.py --teardown

# Remove S3 frontend + CloudFront
uv run python deploy/deploy_frontend.py --teardown

# Remove S3 inbox bucket + Ingest Lambda + EventBridge
uv run python deploy/deploy_s3_inbox.py --teardown

# Remove Aurora + Secrets Manager (last — other resources reference it)
uv run python deploy/deploy_aurora.py --teardown
```

**VPC Endpoints** (created by `deploy_s3_inbox.py`) need separate cleanup:

```bash
aws ec2 delete-vpc-endpoints --vpc-endpoint-ids <bedrock-vpce-id> <secretsmanager-vpce-id> --region us-west-2
```

---

## Troubleshooting

| Issue | Solution |
|---|---|
| `ModuleNotFoundError: pgvector` | Run `CREATE EXTENSION IF NOT EXISTS vector;` on Aurora |
| Amazon Bedrock `AccessDeniedException` | Enable model access in Amazon Bedrock console for your region |
| Aurora connection timeout (local) | The deploy script auto-adds your IP. If your IP changed: see "Manual SG fix" below |
| Aurora connection timeout (Lambda) | Lambda must be VPC-attached — `deploy_s3_inbox.py` handles this automatically |
| Lambda `No module named psycopg2` | The deploy script creates a psycopg2 layer automatically |
| Lambda timeout on Amazon Bedrock calls | VPC endpoints required — `deploy_s3_inbox.py` creates them automatically |
| Lambda timeout on Secrets Manager | VPC endpoints must cover ALL Lambda subnets/AZs. If Lambda has 4 subnets across 4 AZs but the endpoint only covers 3, requests from the missing AZ will hang. Fix: `aws ec2 modify-vpc-endpoint --vpc-endpoint-id <id> --add-subnet-ids <missing-subnet>` |
| S3 upload "Failed to fetch" (CORS) | The deploy script configures CORS automatically. If you add a new origin, re-run the script |
| Pass 2 returns empty analysis | Verify Claude Sonnet 4.5 model access is enabled |
| Port 3000/8000 already in use | `python prototype/kill_ports.py` or kill the process manually |

**Manual SG fix** (if your IP changed after initial deploy):

```bash
# Find your current public IP
curl -s https://checkip.amazonaws.com

# Add it to Aurora's security group (replace SG_ID and YOUR_IP)
aws ec2 authorize-security-group-ingress \
  --group-id sg-XXXXXXXXX \
  --protocol tcp --port 5432 \
  --cidr YOUR_IP/32 \
  --region us-west-2
```

Or re-run `uv run python deploy/deploy_aurora.py` — it will detect your current IP and add it.

---

## Required AWS IAM permissions

Minimum IAM policy for deploying all resources:

```json
{
  "Effect": "Allow",
  "Action": [
    "rds:CreateDBCluster", "rds:CreateDBInstance", "rds:DescribeDBClusters", "rds:ModifyDBCluster",
    "secretsmanager:CreateSecret", "secretsmanager:GetSecretValue",
    "bedrock:InvokeModel",
    "lambda:CreateFunction", "lambda:UpdateFunctionCode", "lambda:PublishLayerVersion",
    "s3:CreateBucket", "s3:PutObject", "s3:PutBucketNotificationConfiguration",
    "events:PutRule", "events:PutTargets",
    "ec2:CreateSecurityGroup", "ec2:AuthorizeSecurityGroupIngress", "ec2:CreateVpcEndpoint",
    "ssm:PutParameter", "ssm:GetParameter",
    "iam:CreateRole", "iam:PutRolePolicy", "iam:PassRole",
    "apigateway:*", "cloudfront:*", "logs:*"
  ],
  "Resource": "*"
}
```

---

## Amazon Bedrock model access

Ensure the following models are enabled in your Amazon Bedrock console:

| Model | Model ID | Purpose |
|---|---|---|
| Amazon Titan Text Embeddings v2 | `amazon.titan-embed-text-v2:0` | Pass 1: Generate 1024-dim embeddings |
| Claude Sonnet 4.5 (inference profile) | `us.anthropic.claude-sonnet-4-5-20250929-v1:0` | Pass 2: Structured similarity analysis |

> Claude Sonnet 4.5 uses inference profiles with the `us.` prefix for cross-region routing. The model ID lives in `pipeline/pipeline_config.json` — swap to a different model without code changes.

---

## File reference

| File | Purpose |
|---|---|
| `deploy/config.example.yaml` | Deployment input template — copy to `config.yaml` and fill in |
| `deploy/config.yaml` | Your account/region/preferences (gitignored) |
| `deploy/outputs.yaml` | Auto-generated resource ARNs and URLs after deploy (gitignored) |
| `deploy/deploy_config.py` | Shared config loader used by all deploy scripts |
| `deploy/deploy_aurora.py` | Provisions Aurora Serverless v2 + Secrets Manager |
| `deploy/deploy_s3_inbox.py` | Creates S3 inbox + EventBridge + Lambda (VPC-attached) |
| `deploy/deploy_lambda_api.py` | Deploys FastAPI as Lambda + API Gateway (VPC-attached) |
| `deploy/deploy_frontend.py` | Builds UI, deploys to S3 + CloudFront, sets CORS on Lambda |
| `deploy/promote.py` | Smart promotion (detects changes, deploys what's needed) |
| `deploy/teardown_all.py` | Full teardown — removes all project resources from an account |
| `deploy/sync_config.py` | SSM Parameter Store push/pull for team config sharing |
| `lambda/ingest_handler.py` | S3 event handler (embed + insert + detect) |
| `db/seed/generate_invoices.py` | Synthetic invoice generator |
| `db/seed/embed_and_seed.py` | Embeds descriptions + seeds Aurora |
| `pipeline/pipeline_config.json` | Externalized thresholds and model IDs |
| `pipeline/engine_c/orchestrator.py` | Two-pass detection logic |
| `app/start_servers.py` | Launches both servers (local dev) |

---

## Next steps

- [demo-script.md](../demo/demo-script.md) — Guided demo walkthrough with talking points
- [OPERATIONS.md](OPERATIONS.md) — AWS resources, deployment details, runbook, testing
- [ARCHITECTURE-1.md](ARCHITECTURE-1.md) — System architecture diagrams (PoC, Production, End-to-End)
- [ARCHITECTURE-2.md](ARCHITECTURE-2.md) — Detection logic, data flows, DB schema, and design decisions FAQ
- [PRODUCTION.md](PRODUCTION.md) — Production migration planning and handoff options
