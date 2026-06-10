<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Lambda — Serverless Handlers

Lambda functions for the production deployment. Each handler serves a different purpose.

## Handlers

| File | Trigger | Purpose |
|---|---|---|
| `api_handler.py` | API Gateway (HTTP) | Production API — wraps FastAPI via Mangum adapter |
| `ingest_handler.py` | EventBridge (S3 upload) | Event-driven ingestion — processes new invoices dropped into S3 |

## API Handler (`api_handler.py`)

Wraps the same FastAPI application from `app/api-server/` using Mangum. Deployed behind API Gateway.

```python
from mangum import Mangum
handler = Mangum(app)
```

Same code, same routes — just packaged for Lambda instead of uvicorn.

## Ingest Handler (`ingest_handler.py`)

Triggered when a JSON file is uploaded to the S3 inbox bucket:

1. Downloads the invoice JSON from S3
2. Generates embeddings via Amazon Bedrock (Amazon Titan)
3. Inserts into Amazon Aurora
4. Runs Pass 1 similarity check
5. If candidates found, runs Pass 2 (Claude analysis)
6. Moves the file to `processed/` prefix

## Deployment

```bash
uv run python deploy/deploy_lambda_api.py    # API handler
uv run python deploy/deploy_s3_inbox.py      # Ingest handler + EventBridge rule
```

## Environment variables (set by deploy scripts)

| Variable | Used by | Description |
|---|---|---|
| `AURORA_SECRET_ARN` | Both | Secrets Manager ARN for DB credentials |
| `AURORA_CLUSTER_ENDPOINT` | Both | Aurora cluster endpoint |
| `LLM_MODEL_ID` | Both | Amazon Bedrock model for Pass 2 analysis |
| `PASS1_THRESHOLD` | Ingest | Cosine similarity threshold (default: 0.50) |
| `S3_PROCESSED_PREFIX` | Ingest | Where to move processed files |
