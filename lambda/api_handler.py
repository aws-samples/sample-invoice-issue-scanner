# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Lambda handler for the FastAPI Invoice Review API.

Uses Mangum to translate API Gateway events into ASGI requests
that FastAPI handles identically to local uvicorn execution.

Works in two contexts:
  - Lambda container: all files flat in /var/task/
  - Local testing:    run from project root

Deploy with: uv run python deploy/deploy_lambda_api.py
"""

import sys
from pathlib import Path

TASK_ROOT = Path(__file__).parent

# In Lambda container, everything is flat in /var/task/
# Locally, we need to add project root + api-server dir
if (TASK_ROOT / "main.py").exists():
    # Lambda container layout — main.py is alongside this file
    sys.path.insert(0, str(TASK_ROOT))
else:
    # Local dev layout — resolve from project structure
    PROJECT_ROOT = TASK_ROOT.parent
    sys.path.insert(0, str(PROJECT_ROOT))
    sys.path.insert(0, str(PROJECT_ROOT / "app" / "api-server"))

from mangum import Mangum
from main import app

handler = Mangum(app, lifespan="off")
