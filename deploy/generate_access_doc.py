# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Generate docs/engineering/ACCESS.md with real values from deploy outputs.

Reads deploy/config.yaml and deploy/outputs.yaml (plus per-resource JSON configs)
to produce a complete access reference document. The generated file is gitignored.

Usage:
    uv run python deploy/generate_access_doc.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from deploy_config import load_config, load_outputs, DEPLOY_DIR

PROJECT_ROOT = DEPLOY_DIR.parent
OUTPUT_DOC = PROJECT_ROOT / "docs" / "engineering" / "ACCESS.md"

cfg = load_config()
outputs = load_outputs()

aws_cfg = cfg.get("aws", {})
aurora_cfg = cfg.get("aurora", {})
lambda_cfg = cfg.get("lambda", {})
app_cfg = cfg.get("app", {})
region = aws_cfg.get("region", "us-west-2")
account_id = aws_cfg.get("account_id", "UNKNOWN")

aurora_out = outputs.get("aurora", {})
s3_out = outputs.get("s3_inbox", {})
lambda_api_out = outputs.get("lambda_api", {})
frontend_out = outputs.get("frontend", {})

# Also read per-resource JSON configs for any extra fields
def load_json(name):
    p = DEPLOY_DIR / name
    if p.exists():
        return json.loads(p.read_text())
    return {}

aurora_json = load_json("aurora_config.json")
s3_json = load_json("s3_inbox_config.json")
lambda_json = load_json("lambda_api_config.json")
frontend_json = load_json("frontend_config.json")

# Merge (outputs.yaml takes precedence, JSON fills gaps)
aurora = {**aurora_json, **aurora_out}
s3 = {**s3_json, **s3_out}
lam = {**lambda_json, **lambda_api_out}
fe = {**frontend_json, **frontend_out}

cf_url = fe.get("url", fe.get("cloudfront_domain", "NOT DEPLOYED"))
api_url = lam.get("api_url", "NOT DEPLOYED")
password = app_cfg.get("password", "<NOT SET>")
username = app_cfg.get("username", "admin")

pipeline_config_path = PROJECT_ROOT / "pipeline" / "pipeline_config.json"
models = json.loads(pipeline_config_path.read_text()).get("models", {}) if pipeline_config_path.exists() else {}

doc = f"""# AWS Resources & Access Reference

> **Auto-generated** by `deploy/generate_access_doc.py` from `config.yaml` + `outputs.yaml`.
> Do NOT commit this file — it contains account-specific values.
> Regenerate after any deploy: `uv run python deploy/generate_access_doc.py`

---

## Application Login

| Field | Value |
|-------|-------|
| **URL (local)** | http://localhost:3000 |
| **URL (prod)** | {cf_url} |
| **Username** | `{username}` |
| **Password** | `{password}` |

---

## AWS Account

| Field | Value |
|-------|-------|
| Account ID | `{account_id}` |
| Region | `{region}` (all resources: Aurora, S3, Lambda, CloudFront, VPC endpoints) |

---

## Resource Inventory

### Aurora Serverless v2 (PostgreSQL 16 + pgvector)

| Property | Value |
|----------|-------|
| Cluster ID | `{aurora.get("cluster_id", aurora_cfg.get("cluster_id", ""))}` |
| Endpoint | `{aurora.get("cluster_endpoint", "")}` |
| Port | `{aurora.get("port", 5432)}` |
| Database | `{aurora.get("database", aurora_cfg.get("database_name", ""))}` |
| Secret ARN | `{aurora.get("secret_arn", "")}` |
| Console | [RDS Clusters ({region})](https://{ region}.console.aws.amazon.com/rds/home?region={region}#database:id={aurora.get("cluster_id", "")};is-cluster=true) |

### S3 Inbox (Event-Driven Ingestion)

| Property | Value |
|----------|-------|
| Bucket | `{s3.get("bucket_name", "")}` |
| Input Prefix | `{s3.get("input_prefix", "input/")}` |
| Processed Prefix | `{s3.get("processed_prefix", "processed/")}` |
| Console | [S3 Bucket](https://s3.console.aws.amazon.com/s3/buckets/{s3.get("bucket_name", "")}?region={region}) |

### Lambda — Ingest Handler

| Property | Value |
|----------|-------|
| Function Name | `{s3.get("lambda_name", lambda_cfg.get("ingest_function_name", ""))}` |
| ARN | `{s3.get("lambda_arn", "")}` |
| Console | [Lambda Function](https://{region}.console.aws.amazon.com/lambda/home?region={region}#/functions/{s3.get("lambda_name", "")}) |

### Lambda — API

| Property | Value |
|----------|-------|
| Function Name | `{lam.get("function_name", lambda_cfg.get("api_function_name", ""))}` |
| API Gateway URL | `{api_url}` |
| ARN | `{lam.get("function_arn", "")}` |
| Console | [Lambda Function](https://{region}.console.aws.amazon.com/lambda/home?region={region}#/functions/{lam.get("function_name", "")}) |

### CloudFront + Frontend

| Property | Value |
|----------|-------|
| Distribution ID | `{fe.get("distribution_id", "")}` |
| Domain | `{fe.get("cloudfront_domain", "")}` |
| URL | {cf_url} |
| S3 Bucket | `{fe.get("bucket_name", "")}` |
| Console | [CloudFront](https://us-east-1.console.aws.amazon.com/cloudfront/v4/home#/distributions) |

### Bedrock Models

| Model | ID |
|-------|-----|
| Titan Embeddings v2 | `{models.get("embedding_model_id", "amazon.titan-embed-text-v2:0")}` |
| Claude (LLM) | `{models.get("llm_model_id", "")}` |

---

## Config Files

| File | Purpose | Committed? |
|------|---------|-----------|
| `deploy/config.yaml` | Input parameters (account, region, preferences) | No (gitignored) |
| `deploy/outputs.yaml` | Auto-generated resource ARNs, URLs, endpoints | No (gitignored) |
| `deploy/config.example.yaml` | Template — copy to config.yaml | Yes |
| `docs/engineering/ACCESS.example.md` | Template for this doc | Yes |

---

## Team Onboarding

```bash
# After getting AWS credentials:
uv run python deploy/sync_config.py pull

# Generates this doc locally:
uv run python deploy/generate_access_doc.py
```
"""

OUTPUT_DOC.write_text(doc.strip() + "\n")
print(f"  Generated: {OUTPUT_DOC}")
print(f"  (This file is gitignored — do not commit)")
