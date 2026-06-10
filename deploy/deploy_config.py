# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Shared config loader for all deploy scripts.

Reads deploy/config.yaml for input parameters and writes deploy/outputs.yaml
with created resource ARNs, URLs, and endpoints after deployment.

Usage in deploy scripts:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from deploy_config import config, save_output, load_outputs
"""

from pathlib import Path

import yaml

DEPLOY_DIR = Path(__file__).parent
CONFIG_PATH = DEPLOY_DIR / "config.yaml"
CONFIG_EXAMPLE_PATH = DEPLOY_DIR / "config.example.yaml"
OUTPUTS_PATH = DEPLOY_DIR / "outputs.yaml"


def load_config() -> dict:
    """Load deploy/config.yaml. Fails with helpful message if missing."""
    if not CONFIG_PATH.exists():
        print(f"\n  ERROR: {CONFIG_PATH} not found.")
        print("  Copy the example and fill in your values:")
        print("    cp deploy/config.example.yaml deploy/config.yaml\n")
        raise SystemExit(1)
    return yaml.safe_load(CONFIG_PATH.read_text())


def load_outputs() -> dict:
    """Load deploy/outputs.yaml (previously created resources). Returns {} if missing."""
    if not OUTPUTS_PATH.exists():
        return {}
    return yaml.safe_load(OUTPUTS_PATH.read_text()) or {}


def save_output(section: str, data: dict):
    """Append/update a section in deploy/outputs.yaml."""
    outputs = load_outputs()
    outputs[section] = data
    OUTPUTS_PATH.write_text(yaml.dump(outputs, default_flow_style=False, sort_keys=False))
    print(f"  Outputs saved to: {OUTPUTS_PATH} [{section}]")


config = load_config() if CONFIG_PATH.exists() else {}

# Convenience accessors
AWS_REGION = config.get("aws", {}).get("region", "us-west-2")
AWS_PROFILE = config.get("aws", {}).get("profile", "default")
ACCOUNT_ID = config.get("aws", {}).get("account_id", "")


def get_session() -> "boto3.Session":
    """Return a boto3 Session using the profile from config.yaml."""
    import boto3
    return boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION)
