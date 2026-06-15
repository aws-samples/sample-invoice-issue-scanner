# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
FastAPI server for the Invoice Review System (live Amazon Bedrock-powered).

Usage:
    cd inv-mgmt
    uv run uvicorn main:app --port 8000 --reload --app-dir app/api-server
"""

import sys
from pathlib import Path

# Add project root for pipeline imports
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
# Add api-server dir for local imports (db, routes)
sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Invoice Review System — Engine C API",
    description="AI-powered invoice similarity detection using Amazon Bedrock + pgvector",
    version="1.0.0",
)

import os as _os

_cors_origins = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://localhost:3002",
    "http://localhost:3003",
    "http://localhost:3004",
    "http://localhost:5173",
]
# Lambda: CORS origin(s) from env var set during deploy (comma-separated)
if _os.environ.get("CORS_ORIGIN"):
    _cors_origins.extend(o.strip() for o in _os.environ["CORS_ORIGIN"].split(","))
# Local dev: read from frontend_config.json if present
else:
    _frontend_config = PROJECT_ROOT / "deploy" / "frontend_config.json"
    if _frontend_config.exists():
        import json as _json
        _fc = _json.loads(_frontend_config.read_text())
        if _fc.get("url"):
            _cors_origins.append(_fc["url"])

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from routes.similarity import router as similarity_router
from routes.invoices import router as invoices_router

app.include_router(similarity_router)
app.include_router(invoices_router)

try:
    from routes.ingest import router as ingest_router
    app.include_router(ingest_router)
    print(f"[INGEST] Loaded {len(ingest_router.routes)} ingest routes")
except Exception as e:
    print(f"[INGEST] FAILED to load ingest routes: {e}")
    import traceback
    traceback.print_exc()
