# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Sync deploy configs to/from AWS SSM Parameter Store.

Allows team members to share infrastructure config without re-deploying.
The deployer pushes configs after deploy; new developers pull to onboard.

Usage:
    uv run python deploy/sync_config.py push     # Upload local configs to SSM
    uv run python deploy/sync_config.py pull     # Download configs from SSM to local
    uv run python deploy/sync_config.py status   # Show what's in SSM vs local

Config files managed:
    deploy/aurora_config.json
    deploy/s3_inbox_config.json
    deploy/lambda_api_config.json
    deploy/frontend_config.json
"""

import argparse
import json
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).parent))
from deploy_config import AWS_REGION, get_session

SSM_PREFIX = "/inv-mgmt/config"
DEPLOY_DIR = Path(__file__).parent

CONFIG_FILES = {
    "aurora": DEPLOY_DIR / "aurora_config.json",
    "s3-inbox": DEPLOY_DIR / "s3_inbox_config.json",
    "lambda-api": DEPLOY_DIR / "lambda_api_config.json",
    "frontend": DEPLOY_DIR / "frontend_config.json",
}


def get_ssm_client():
    return get_session().client("ssm", region_name=AWS_REGION)


def push(ssm):
    """Push local config files to SSM Parameter Store."""
    pushed = 0
    for name, path in CONFIG_FILES.items():
        if not path.exists():
            print(f"  [skip] {path.name} (not found locally)")
            continue

        param_name = f"{SSM_PREFIX}/{name}"
        value = path.read_text().strip()

        try:
            ssm.put_parameter(
                Name=param_name,
                Value=value,
                Type="String",
                Overwrite=True,
                Description=f"inv-mgmt deploy config: {name}",
            )
            print(f"  [push] {path.name} -> {param_name}")
            pushed += 1
        except ClientError as e:
            print(f"  [ERROR] {path.name}: {e}")

    print(f"\n  {pushed} config(s) pushed to SSM ({SSM_PREFIX}/*).")
    print(f"  Team members can run: uv run python deploy/sync_config.py pull")


def pull(ssm):
    """Pull configs from SSM Parameter Store to local files."""
    pulled = 0
    for name, path in CONFIG_FILES.items():
        param_name = f"{SSM_PREFIX}/{name}"

        try:
            resp = ssm.get_parameter(Name=param_name)
            value = resp["Parameter"]["Value"]

            # Validate it's valid JSON
            parsed = json.loads(value)
            path.write_text(json.dumps(parsed, indent=2))
            print(f"  [pull] {param_name} -> {path.name}")
            pulled += 1
        except ClientError as e:
            if e.response["Error"]["Code"] == "ParameterNotFound":
                print(f"  [skip] {param_name} (not in SSM)")
            else:
                print(f"  [ERROR] {param_name}: {e}")

    if pulled:
        print(f"\n  {pulled} config(s) pulled from SSM.")
        print(f"  You can now run: python app/start_servers.py")
    else:
        print(f"\n  No configs found in SSM. Has someone deployed yet?")
        print(f"  The deployer needs to run: uv run python deploy/sync_config.py push")


def show_status(ssm):
    """Compare local vs SSM state."""
    print(f"\n  {'Config':<20} {'Local':<15} {'SSM':<15} {'Match'}")
    print(f"  {'-' * 20} {'-' * 15} {'-' * 15} {'-' * 8}")

    for name, path in CONFIG_FILES.items():
        param_name = f"{SSM_PREFIX}/{name}"
        local_exists = path.exists()

        try:
            resp = ssm.get_parameter(Name=param_name)
            ssm_exists = True
            ssm_value = resp["Parameter"]["Value"]
        except ClientError:
            ssm_exists = False
            ssm_value = None

        if local_exists and ssm_exists:
            local_value = path.read_text().strip()
            match = "yes" if json.loads(local_value) == json.loads(ssm_value) else "DRIFT"
        else:
            match = "-"

        local_str = "exists" if local_exists else "missing"
        ssm_str = "exists" if ssm_exists else "missing"
        print(f"  {name:<20} {local_str:<15} {ssm_str:<15} {match}")

    print(f"\n  SSM path: {SSM_PREFIX}/*")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Sync deploy configs to/from SSM Parameter Store",
        epilog="New developer onboarding: run 'pull' to get configs without re-deploying.",
    )
    parser.add_argument(
        "action",
        choices=["push", "pull", "status"],
        help="push: upload local -> SSM | pull: download SSM -> local | status: compare",
    )
    args = parser.parse_args()

    ssm = get_ssm_client()

    if args.action == "push":
        print(f"\n=== Pushing configs to SSM Parameter Store ===\n")
        push(ssm)
    elif args.action == "pull":
        print(f"\n=== Pulling configs from SSM Parameter Store ===\n")
        pull(ssm)
    elif args.action == "status":
        print(f"\n=== Config Sync Status ===")
        show_status(ssm)
