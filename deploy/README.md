<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Deployment Scripts

Python boto3 deployment scripts for AWS resources. One script per resource.

## Scripts (to be created)

| Script | Resource | Description |
|--------|----------|-------------|
| `deploy_lambda_zip.py` | Lambda | Package and deploy the Lambda handler |
| `deploy_api_gateway.py` | API Gateway | Create REST API with Lambda integration |
| `deploy_sagemaker_endpoint.py` | SageMaker | Deploy embedding model endpoint |
| `deploy_agentcore.py` | AgentCore | Deploy agent runtime container |

## Usage

```bash
uv run python deploy/deploy_lambda_zip.py
```
