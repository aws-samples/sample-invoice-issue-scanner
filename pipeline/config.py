# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Configuration for the AI Similarity Detection pipeline (Engine C).

All tunable parameters are externalized to pipeline_config.json.
Edit that file to adjust thresholds per customer — no code changes needed.
"""

import json
from pathlib import Path

CONFIG_PATH = Path(__file__).parent / "pipeline_config.json"
AURORA_CONFIG_PATH = Path(__file__).parent.parent / "deploy" / "aurora_config.json"

# --- Defaults (used if pipeline_config.json is missing) ---
_DEFAULTS = {
    "thresholds": {
        "pass1_cosine": 0.50,
        "pass2_ai_score": 0.85,
        "lookback_days": 90,
    },
    "models": {
        "embedding_model_id": "amazon.titan-embed-text-v2:0",
        "llm_model_id": "us.anthropic.claude-sonnet-4-5-20250929-v1:0",
        "aws_region": "us-west-2",
    },
    "filters": {
        "gl_code_keywords": ["Maintenance Expense", "HVAC"],
        "same_vendor": True,
        "same_site": True,
    },
}


def _load_config() -> dict:
    """Load pipeline_config.json, falling back to defaults if missing."""
    if CONFIG_PATH.exists():
        user_config = json.loads(CONFIG_PATH.read_text())
        merged = {}
        for section, defaults in _DEFAULTS.items():
            merged[section] = {**defaults, **(user_config.get(section, {}))}
        return merged
    return _DEFAULTS


_config = _load_config()

# --- Thresholds ---
PASS1_THRESHOLD: float = _config["thresholds"]["pass1_cosine"]
PASS2_THRESHOLD: float = _config["thresholds"]["pass2_ai_score"]
DASHBOARD_MIN_AI_SCORE: float = _config["thresholds"].get("dashboard_min_ai_score", 0.85)
LOOKBACK_DAYS: int = _config["thresholds"]["lookback_days"]

# --- Amazon Bedrock Model IDs ---
EMBEDDING_MODEL_ID: str = _config["models"]["embedding_model_id"]
LLM_MODEL_ID: str = _config["models"]["llm_model_id"]
AWS_REGION: str = _config["models"]["aws_region"]

# --- Filters ---
GL_CODE_KEYWORDS: list[str] = _config["filters"]["gl_code_keywords"]
SAME_VENDOR_REQUIRED: bool = _config["filters"]["same_vendor"]
SAME_SITE_REQUIRED: bool = _config["filters"]["same_site"]


DEPLOY_CONFIG_PATH = Path(__file__).parent.parent / "deploy" / "config.yaml"


def get_boto3_session():
    """Return a boto3 session using the profile from deploy/config.yaml.
    In Lambda (no config.yaml), uses IAM role credentials with no profile."""
    import boto3
    if DEPLOY_CONFIG_PATH.exists():
        import yaml
        cfg = yaml.safe_load(DEPLOY_CONFIG_PATH.read_text())
        profile = cfg.get("aws", {}).get("profile", "default")
        return boto3.Session(profile_name=profile, region_name=AWS_REGION)
    return boto3.Session(region_name=AWS_REGION)


def load_aurora_config() -> dict:
    """Load Aurora connection details from deploy config or environment variables."""
    import os

    # Lambda environment: config comes from env vars
    if os.environ.get("AURORA_SECRET_ARN"):
        return {
            "secret_arn": os.environ["AURORA_SECRET_ARN"],
            "cluster_endpoint": os.environ["AURORA_CLUSTER_ENDPOINT"],
            "port": int(os.environ.get("AURORA_PORT", "5432")),
            "database": os.environ.get("AURORA_DATABASE", "invoices"),
            "region": os.environ.get("AWS_REGION_NAME", AWS_REGION),
        }

    # Local dev: config comes from file
    if not AURORA_CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Aurora config not found at {AURORA_CONFIG_PATH}. "
            f"Run 'uv run python deploy/deploy_aurora.py' first."
        )
    return json.loads(AURORA_CONFIG_PATH.read_text())


def get_db_connection_string() -> str:
    """Build asyncpg-compatible connection string from config + Secrets Manager."""
    config = load_aurora_config()
    sm_client = get_boto3_session().client("secretsmanager", region_name=config["region"])
    secret = json.loads(
        sm_client.get_secret_value(SecretId=config["secret_arn"])["SecretString"]
    )

    return (
        f"postgresql://{secret['username']}:{secret['password']}"
        f"@{config['cluster_endpoint']}:{config['port']}/{config['database']}"
        f"?sslmode=require"
    )


def print_config():
    """Print current config for debugging."""
    print(f"  Pass 1 cosine threshold: {PASS1_THRESHOLD}")
    print(f"  Pass 2 AI score threshold: {PASS2_THRESHOLD}")
    print(f"  Lookback days: {LOOKBACK_DAYS}")
    print(f"  Embedding model: {EMBEDDING_MODEL_ID}")
    print(f"  LLM model: {LLM_MODEL_ID}")
    print(f"  GL code keywords: {GL_CODE_KEYWORDS}")
    print(f"  Same vendor required: {SAME_VENDOR_REQUIRED}")
    print(f"  Same site required: {SAME_SITE_REQUIRED}")
