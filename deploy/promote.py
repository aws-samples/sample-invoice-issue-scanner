# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Smart promotion of local changes to production (Lambda + CloudFront).

Detects which files changed since the last deploy and only promotes what's needed.

Usage:
    uv run python deploy/promote.py          # Auto-detect and deploy changes
    uv run python deploy/promote.py --api    # Force API deploy
    uv run python deploy/promote.py --ui     # Force UI deploy
    uv run python deploy/promote.py --all    # Force both
    uv run python deploy/promote.py --dry    # Show what would be deployed

Cross-platform: works on Windows and macOS.
"""

import argparse
import json
import mimetypes
import os
import platform
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).parent))
from deploy_config import AWS_REGION, get_session

PROJECT_ROOT = Path(__file__).parent.parent
LAMBDA_CONFIG_PATH = PROJECT_ROOT / "deploy" / "lambda_api_config.json"
FRONTEND_CONFIG_PATH = PROJECT_ROOT / "deploy" / "frontend_config.json"
DEPLOY_STATE_PATH = PROJECT_ROOT / "deploy" / ".last_promote.json"
BUILD_DIR = PROJECT_ROOT / "deploy" / ".build"
ZIP_PATH = PROJECT_ROOT / "deploy" / "function.zip"
UI_DIR = PROJECT_ROOT / "app" / "ui"
DIST_DIR = UI_DIR / "dist"

IS_WINDOWS = platform.system() == "Windows"
REGION = AWS_REGION

# File patterns that map to each deployment target
UI_PATHS = ["app/ui/src", "app/ui/public", "app/ui/index.html"]
API_PATHS = ["app/api-server", "lambda/api_handler.py"]
PIPELINE_PATHS = ["pipeline"]
DB_PATHS = ["db/schema.sql", "db/seed"]


def _get_project_prefix() -> str:
    """Get the relative path from git root to project root (e.g. 'inv-mgmt/')."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(PROJECT_ROOT),
            capture_output=True, text=True, check=True,
        )
        git_root = Path(result.stdout.strip())
        rel = PROJECT_ROOT.resolve().relative_to(git_root.resolve())
        prefix = str(rel).replace("\\", "/")
        return (prefix + "/") if prefix and prefix != "." else ""
    except (subprocess.CalledProcessError, ValueError):
        return ""


def _strip_prefix(files: list[str], prefix: str) -> list[str]:
    """Strip the project prefix from git-relative paths."""
    if not prefix:
        return files
    return [f[len(prefix):] for f in files if f.startswith(prefix)]


def get_git_changes_since(last_commit: str | None) -> list[str]:
    """Get list of changed files since a given commit hash (relative to project root)."""
    prefix = _get_project_prefix()

    if not last_commit:
        return _strip_prefix(_get_all_tracked_files(), prefix)

    try:
        result = subprocess.run(
            ["git", "diff", "--name-only", last_commit, "HEAD"],
            cwd=str(PROJECT_ROOT),
            capture_output=True, text=True, check=True,
        )
        changed = result.stdout.strip().splitlines()

        # Also include uncommitted changes (staged + unstaged)
        result2 = subprocess.run(
            ["git", "diff", "--name-only", "HEAD"],
            cwd=str(PROJECT_ROOT),
            capture_output=True, text=True, check=True,
        )
        uncommitted = result2.stdout.strip().splitlines()

        result3 = subprocess.run(
            ["git", "diff", "--name-only", "--cached"],
            cwd=str(PROJECT_ROOT),
            capture_output=True, text=True, check=True,
        )
        staged = result3.stdout.strip().splitlines()

        all_changes = list(set(changed + uncommitted + staged))
        return _strip_prefix(all_changes, prefix)
    except subprocess.CalledProcessError:
        return _strip_prefix(_get_all_tracked_files(), prefix)


def _get_all_tracked_files() -> list[str]:
    """Fallback: get all tracked files (first deploy). Returns git-root-relative paths."""
    try:
        result = subprocess.run(
            ["git", "ls-files"],
            cwd=str(PROJECT_ROOT),
            capture_output=True, text=True, check=True,
        )
        return result.stdout.strip().splitlines()
    except subprocess.CalledProcessError:
        return []


def get_current_commit() -> str | None:
    """Get current HEAD commit hash."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(PROJECT_ROOT),
            capture_output=True, text=True, check=True,
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError:
        return None


def load_deploy_state() -> dict:
    """Load the last deployment state."""
    if DEPLOY_STATE_PATH.exists():
        return json.loads(DEPLOY_STATE_PATH.read_text())
    return {}


def save_deploy_state(state: dict):
    """Save the current deployment state."""
    DEPLOY_STATE_PATH.write_text(json.dumps(state, indent=2))


def classify_changes(changed_files: list[str]) -> dict[str, list[str]]:
    """Classify changed files into deployment targets."""
    targets = {"ui": [], "api": [], "pipeline": [], "db": []}

    for f in changed_files:
        normalized = f.replace("\\", "/")
        for path in UI_PATHS:
            if normalized.startswith(path):
                targets["ui"].append(f)
                break
        for path in API_PATHS:
            if normalized.startswith(path):
                targets["api"].append(f)
                break
        for path in PIPELINE_PATHS:
            if normalized.startswith(path):
                targets["pipeline"].append(f)
                break
        for path in DB_PATHS:
            if normalized.startswith(path):
                targets["db"].append(f)
                break

    return targets


def promote_api():
    """Re-package and update Lambda function code."""
    if not LAMBDA_CONFIG_PATH.exists():
        print("  ERROR: deploy/lambda_api_config.json not found.")
        print("  Run 'uv run python deploy/deploy_lambda_api.py' first.")
        return False

    config = json.loads(LAMBDA_CONFIG_PATH.read_text())
    function_name = config["function_name"]

    # Package code
    print("  Packaging application code...")
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True)
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()

    code_map = {
        "app/api-server/main.py": "main.py",
        "app/api-server/db.py": "db.py",
        "app/api-server/routes": "routes",
        "pipeline": "pipeline",
        "lambda/api_handler.py": "api_handler.py",
        "deploy/aurora_config.json": "deploy/aurora_config.json",
    }

    for src_rel, dst_rel in code_map.items():
        src = PROJECT_ROOT / src_rel
        dst = BUILD_DIR / dst_rel
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        elif src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    for cache_dir in BUILD_DIR.rglob("__pycache__"):
        shutil.rmtree(cache_dir)

    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in BUILD_DIR.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, str(file_path.relative_to(BUILD_DIR)).replace("\\", "/"))

    size_kb = ZIP_PATH.stat().st_size / 1024
    print(f"  Package: {size_kb:.0f} KB")

    # Update Lambda
    print(f"  Updating Lambda: {function_name}...")
    lambda_client = get_session().client("lambda", region_name=REGION)

    with open(ZIP_PATH, "rb") as f:
        lambda_client.update_function_code(
            FunctionName=function_name,
            ZipFile=f.read(),
        )

    waiter = lambda_client.get_waiter("function_updated_v2")
    waiter.wait(FunctionName=function_name)

    # Cleanup
    shutil.rmtree(BUILD_DIR)

    print(f"  Live at: {config['api_url']}")
    return True


def promote_ui():
    """Rebuild React app and upload to S3 + invalidate CloudFront."""
    if not FRONTEND_CONFIG_PATH.exists():
        print("  ERROR: deploy/frontend_config.json not found.")
        print("  Run 'uv run python deploy/deploy_frontend.py' first.")
        return False

    config = json.loads(FRONTEND_CONFIG_PATH.read_text())
    bucket_name = config["bucket_name"]
    distribution_id = config["distribution_id"]
    api_url = config["api_url"]

    # Write production env
    env_file = UI_DIR / ".env.production"
    env_file.write_text(f"VITE_API_URL={api_url}\n")

    # Build (shell=True needed on Windows for npm)
    print("  Building React app...")
    subprocess.run(
        ["npm", "run", "build"],
        cwd=str(UI_DIR), check=True, shell=IS_WINDOWS, capture_output=True,
    )

    if not DIST_DIR.exists():
        print("  ERROR: Build failed — dist/ not created")
        return False

    # Upload to S3
    print(f"  Uploading to s3://{bucket_name}/...")
    s3_client = get_session().client("s3", region_name=REGION)
    file_count = 0

    for file_path in DIST_DIR.rglob("*"):
        if not file_path.is_file():
            continue
        key = str(file_path.relative_to(DIST_DIR)).replace("\\", "/")
        content_type, _ = mimetypes.guess_type(str(file_path))
        content_type = content_type or "application/octet-stream"
        cache_control = (
            "no-cache, no-store, must-revalidate"
            if key.endswith(".html")
            else "public, max-age=31536000, immutable"
        )

        s3_client.upload_file(
            str(file_path), bucket_name, key,
            ExtraArgs={"ContentType": content_type, "CacheControl": cache_control},
        )
        file_count += 1

    print(f"  Uploaded {file_count} files")

    # Invalidate CloudFront
    print("  Invalidating CloudFront cache...")
    cf_client = get_session().client("cloudfront", region_name=REGION)
    cf_client.create_invalidation(
        DistributionId=distribution_id,
        InvalidationBatch={
            "Paths": {"Quantity": 1, "Items": ["/*"]},
            "CallerReference": str(int(time.time())),
        },
    )

    print(f"  Live at: https://{config['cloudfront_domain']}")
    return True


def promote_db():
    """Warn about DB changes — these require manual action."""
    print("  Database changes detected. These require manual steps:")
    print("    - Schema changes: run against Aurora via psql or Query Editor")
    print("    - Seed changes:   re-run 'uv run python db/seed/embed_and_seed.py'")
    print("  (Skipping automatic deploy for safety)")
    return True


def main():
    parser = argparse.ArgumentParser(
        description="Smart promotion — detects changes and deploys only what's needed"
    )
    parser.add_argument("--api", action="store_true", help="Force API deploy")
    parser.add_argument("--ui", action="store_true", help="Force UI deploy")
    parser.add_argument("--all", action="store_true", help="Force deploy everything")
    parser.add_argument("--dry", action="store_true", help="Show what would be deployed")
    args = parser.parse_args()

    print(f"\n{'='*50}")
    print(f"  Promote to Production")
    print(f"  Platform: {platform.system()} ({platform.machine()})")
    print(f"{'='*50}\n")

    # Determine what needs deploying
    force_mode = args.api or args.ui or args.all
    state = load_deploy_state()
    last_commit = state.get("last_commit")

    if force_mode:
        deploy_api = args.api or args.all
        deploy_ui = args.ui or args.all
        deploy_db = False
        if not args.dry:
            print(f"  Mode: forced ({'API' if deploy_api else ''}"
                  f"{'+ UI' if deploy_ui else ''})\n")
    else:
        # Auto-detect changes
        changed_files = get_git_changes_since(last_commit)
        targets = classify_changes(changed_files)

        deploy_ui = len(targets["ui"]) > 0
        deploy_api = len(targets["api"]) > 0 or len(targets["pipeline"]) > 0
        deploy_db = len(targets["db"]) > 0

        print(f"  Last deploy: {last_commit[:8] if last_commit else 'never'}")
        print(f"  Changes detected: {len(changed_files)} files\n")

        if targets["ui"]:
            print(f"  UI changes ({len(targets['ui'])} files):")
            for f in targets["ui"][:5]:
                print(f"    - {f}")
            if len(targets["ui"]) > 5:
                print(f"    - ... and {len(targets['ui']) - 5} more")
            print()

        if targets["api"] or targets["pipeline"]:
            api_files = targets["api"] + targets["pipeline"]
            print(f"  API/Pipeline changes ({len(api_files)} files):")
            for f in api_files[:5]:
                print(f"    - {f}")
            if len(api_files) > 5:
                print(f"    - ... and {len(api_files) - 5} more")
            print()

        if targets["db"]:
            print(f"  DB changes ({len(targets['db'])} files):")
            for f in targets["db"]:
                print(f"    - {f}")
            print()

        if not deploy_ui and not deploy_api and not deploy_db:
            print("  No changes detected -- nothing to deploy.\n")
            return

    # Dry run — just show what would happen
    if args.dry:
        print("  [DRY RUN] Would deploy:")
        if deploy_api:
            print("    - API -> Lambda (re-package + update function code)")
        if deploy_ui:
            print("    - UI -> S3 + CloudFront (build + upload + invalidate)")
        if deploy_db:
            print("    - DB -> manual steps required")
        print()
        return

    # Execute deployments
    success = True
    deployed = []

    if deploy_api:
        print("[API] Deploying to Lambda...")
        if promote_api():
            deployed.append("api")
        else:
            success = False
        print()

    if deploy_ui:
        print("[UI] Deploying to CloudFront...")
        if promote_ui():
            deployed.append("ui")
        else:
            success = False
        print()

    if deploy_db:
        print("[DB] Database changes detected...")
        promote_db()
        print()

    # Save state on success
    if success and deployed:
        current_commit = get_current_commit()
        state["last_commit"] = current_commit
        state["last_promote_time"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        state["last_deployed"] = deployed
        save_deploy_state(state)

    print(f"{'='*50}")
    if deployed:
        print(f"  Promoted: {', '.join(deployed)}")
    if not success:
        print("  Some deployments failed — check errors above")
    print(f"{'='*50}\n")


if __name__ == "__main__":
    main()
