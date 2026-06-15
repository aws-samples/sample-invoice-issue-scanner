<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# AWS Resources & Access Reference

> **This is a template.** Real values are in `docs/engineering/ACCESS.md` (gitignored, auto-generated).

---

## Team Member Quick Start (same AWS account, environment already deployed)

If a teammate already deployed the AWS resources and you're joining the same account:

```bash
# 1. Ensure AWS CLI is configured for the shared account
aws sts get-caller-identity   # Should show the team's account ID

# 2. Create your local config
cp deploy/config.example.yaml deploy/config.yaml
# Edit: set aws.account_id, aws.region, aws.profile to match the team account

# 3. Pull all resource configs from SSM (no deployment needed)
uv run python deploy/sync_config.py pull

# 4. Allow your IP to reach Aurora (idempotent — won't recreate anything)
uv run python deploy/deploy_aurora.py

# 5. Generate your personal access reference
uv run python deploy/generate_access_doc.py
```

After step 5, open `docs/engineering/ACCESS.md` — it has all URLs, credentials, and console links.

> **First-time deployer?** See `docs/engineering/QUICKSTART.md` → Path B → Scenario B.

---

## Application Login

| Field | Value |
|-------|-------|
| URL (local) | `http://localhost:3000` |
| URL (prod) | `<cloudfront_url from outputs.yaml>` |
| Username | `admin` |
| Password | `<see deploy/config.yaml → app.password>` |

---

## AWS Account

| Field | Value |
|-------|-------|
| Account ID | `<from deploy/config.yaml → aws.account_id>` |
| Region | `<from deploy/config.yaml → aws.region>` |

---

## Resource Inventory

### Aurora Serverless v2

| Property | Source |
|----------|--------|
| Cluster ID | `config.yaml → aurora.cluster_id` |
| Endpoint | `outputs.yaml → aurora.cluster_endpoint` |
| Port | 5432 |
| Database | `config.yaml → aurora.database_name` |
| Secret ARN | `outputs.yaml → aurora.secret_arn` |

### S3 Inbox

| Property | Source |
|----------|--------|
| Bucket | `outputs.yaml → s3_inbox.bucket_name` |
| Input Prefix | `input/` |
| Processed Prefix | `processed/` |

### Lambda — Ingest Handler

| Property | Source |
|----------|--------|
| Function Name | `config.yaml → lambda.ingest_function_name` |
| ARN | `outputs.yaml → s3_inbox.lambda_arn` |

### Lambda — API

| Property | Source |
|----------|--------|
| Function Name | `config.yaml → lambda.api_function_name` |
| API URL | `outputs.yaml → lambda_api.api_url` |

### CloudFront + Frontend

| Property | Source |
|----------|--------|
| Distribution ID | `outputs.yaml → frontend.distribution_id` |
| URL | `outputs.yaml → frontend.url` |
| S3 Bucket | `outputs.yaml → frontend.bucket_name` |

### Bedrock Models

| Model | ID |
|-------|-----|
| Titan Embeddings v2 | `amazon.titan-embed-text-v2:0` |
| Claude Sonnet 4.6 | `us.anthropic.claude-sonnet-4-6-20260515-v1:0` |

---

## How values flow

```text
deploy/config.yaml          (INPUT — you fill this once)
        ↓
deploy scripts run          (create AWS resources)
        ↓
deploy/outputs.yaml         (OUTPUT — auto-generated, gitignored)
        ↓
deploy/sync_config.py push  (shares to SSM for teammates)
        ↓
deploy/sync_config.py pull  (teammates get outputs locally)
        ↓
deploy/generate_access_doc.py  (renders this doc with real values)
```
