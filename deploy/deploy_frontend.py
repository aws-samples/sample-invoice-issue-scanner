# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Deploy React UI to S3 + CloudFront.

Creates:
  - S3 bucket (static website hosting)
  - CloudFront distribution (CDN + HTTPS)
  - Builds the React app with the production API URL

Usage:
    uv run python deploy/deploy_frontend.py --api-url https://xxxxx.execute-api.us-west-2.amazonaws.com
    uv run python deploy/deploy_frontend.py --teardown

Prerequisites:
    - Node.js 18+ and npm installed
    - API deployed (run deploy_lambda_api.py first to get the API URL)
"""

import argparse
import json
import mimetypes
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import boto3
from botocore.exceptions import ClientError

from deploy_config import load_config, save_output, AWS_REGION, get_session

_cfg = load_config()
_frontend_cfg = _cfg.get("frontend", {})

PROJECT_ROOT = Path(__file__).parent.parent
UI_DIR = PROJECT_ROOT / "app" / "ui"
DIST_DIR = UI_DIR / "dist"
CONFIG_PATH = PROJECT_ROOT / "deploy" / "frontend_config.json"
LAMBDA_CONFIG_PATH = PROJECT_ROOT / "deploy" / "lambda_api_config.json"

REGION = AWS_REGION
BUCKET_PREFIX = _frontend_cfg.get("bucket_prefix", "inv-mgmt-frontend")


def get_account_id() -> str:
    return get_session().client("sts").get_caller_identity()["Account"]


def get_bucket_name() -> str:
    return f"{BUCKET_PREFIX}-{get_account_id()}-{REGION}"


def build_ui(api_url: str):
    """Run npm build with the production API URL."""
    print(f"  Building React app with API URL: {api_url}")

    # Write .env.production for Vite
    env_file = UI_DIR / ".env.production"
    env_file.write_text(f"VITE_API_URL={api_url}\n")

    # Install deps + build
    subprocess.run(["npm", "install"], cwd=str(UI_DIR), check=True, shell=True)
    subprocess.run(["npm", "run", "build"], cwd=str(UI_DIR), check=True, shell=True)

    if not DIST_DIR.exists():
        print("ERROR: Build failed — dist/ directory not created")
        sys.exit(1)

    file_count = sum(1 for _ in DIST_DIR.rglob("*") if _.is_file())
    print(f"  Build complete: {file_count} files in dist/")


def create_s3_bucket(s3_client, bucket_name: str):
    """Create S3 bucket for static hosting."""
    try:
        s3_client.head_bucket(Bucket=bucket_name)
        print(f"  S3 bucket exists: {bucket_name}")
        return
    except ClientError:
        pass

    print(f"  Creating S3 bucket: {bucket_name}")
    create_args = {"Bucket": bucket_name}
    if REGION != "us-east-1":
        create_args["CreateBucketConfiguration"] = {"LocationConstraint": REGION}

    s3_client.create_bucket(**create_args)

    # Block public access (Amazon CloudFront will access via OAC)
    s3_client.put_public_access_block(
        Bucket=bucket_name,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )

    # Server-side encryption (SSE-S3)
    s3_client.put_bucket_encryption(
        Bucket=bucket_name,
        ServerSideEncryptionConfiguration={
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
        },
    )

    # Enforce TLS — deny non-HTTPS requests
    tls_policy = {
        "Version": "2012-10-17",
        "Statement": [{
            "Sid": "DenyInsecureTransport",
            "Effect": "Deny",
            "Principal": "*",
            "Action": "s3:*",
            "Resource": [
                f"arn:aws:s3:::{bucket_name}",
                f"arn:aws:s3:::{bucket_name}/*",
            ],
            "Condition": {"Bool": {"aws:SecureTransport": "false"}},
        }],
    }
    s3_client.put_bucket_policy(Bucket=bucket_name, Policy=json.dumps(tls_policy))

    # Enable bucket versioning
    s3_client.put_bucket_versioning(
        Bucket=bucket_name,
        VersioningConfiguration={"Status": "Enabled"},
    )


def upload_dist(s3_client, bucket_name: str):
    """Upload dist/ contents to S3."""
    print("  Uploading build artifacts to S3...")
    file_count = 0

    for file_path in DIST_DIR.rglob("*"):
        if not file_path.is_file():
            continue

        key = str(file_path.relative_to(DIST_DIR)).replace("\\", "/")
        content_type, _ = mimetypes.guess_type(str(file_path))
        content_type = content_type or "application/octet-stream"

        # Cache static assets aggressively, HTML never
        cache_control = "public, max-age=31536000, immutable"
        if key.endswith(".html"):
            cache_control = "no-cache, no-store, must-revalidate"

        s3_client.upload_file(
            str(file_path),
            bucket_name,
            key,
            ExtraArgs={"ContentType": content_type, "CacheControl": cache_control},
        )
        file_count += 1

    print(f"  Uploaded {file_count} files to s3://{bucket_name}/")


def create_cloudfront_distribution(cf_client, s3_client, bucket_name: str) -> tuple[str, str]:
    """Create CloudFront distribution with OAC for S3. Returns (distribution_id, domain_name)."""
    account_id = get_account_id()
    bucket_domain = f"{bucket_name}.s3.{REGION}.amazonaws.com"

    # Check if distribution already exists
    distributions = cf_client.list_distributions()
    if "DistributionList" in distributions and "Items" in distributions["DistributionList"]:
        for dist in distributions["DistributionList"]["Items"]:
            if bucket_domain in str(dist.get("Origins", {}).get("Items", [])):
                dist_id = dist["Id"]
                domain = dist["DomainName"]
                print(f"  CloudFront distribution exists: https://{domain}")
                return dist_id, domain

    # Create Origin Access Control
    oac_name = f"{bucket_name}-oac"
    try:
        oac_resp = cf_client.create_origin_access_control(
            OriginAccessControlConfig={
                "Name": oac_name,
                "SigningProtocol": "sigv4",
                "SigningBehavior": "always",
                "OriginAccessControlOriginType": "s3",
            }
        )
        oac_id = oac_resp["OriginAccessControl"]["Id"]
    except ClientError:
        # List and find existing OAC
        oacs = cf_client.list_origin_access_controls()["OriginAccessControlList"]["Items"]
        oac_id = next(o["Id"] for o in oacs if o["Name"] == oac_name)

    # Create distribution
    print("  Creating CloudFront distribution...")
    dist_config = {
        "CallerReference": f"inv-mgmt-{int(time.time())}",
        "Comment": "Invoice Review System - Frontend",
        "DefaultCacheBehavior": {
            "TargetOriginId": bucket_name,
            "ViewerProtocolPolicy": "redirect-to-https",
            "CachePolicyId": "658327ea-f89d-4fab-a63d-7e88639e58f6",  # CachingOptimized
            "Compress": True,
            "AllowedMethods": {"Quantity": 2, "Items": ["GET", "HEAD"]},
        },
        "Origins": {
            "Quantity": 1,
            "Items": [{
                "Id": bucket_name,
                "DomainName": bucket_domain,
                "OriginAccessControlId": oac_id,
                "S3OriginConfig": {"OriginAccessIdentity": ""},
            }],
        },
        "Enabled": True,
        "DefaultRootObject": "index.html",
        "ViewerCertificate": {
            "CloudFrontDefaultCertificate": True,
            "MinimumProtocolVersion": "TLSv1.2_2021",
        },
        "CustomErrorResponses": {
            "Quantity": 1,
            "Items": [{
                "ErrorCode": 403,
                "ResponseCode": "200",
                "ResponsePagePath": "/index.html",
                "ErrorCachingMinTTL": 0,
            }],
        },
    }

    resp = cf_client.create_distribution(DistributionConfig=dist_config)
    dist_id = resp["Distribution"]["Id"]
    domain = resp["Distribution"]["DomainName"]

    # Add bucket policy allowing CloudFront OAC access
    bucket_policy = {
        "Version": "2012-10-17",
        "Statement": [{
            "Sid": "AllowCloudFrontServicePrincipalReadOnly",
            "Effect": "Allow",
            "Principal": {"Service": "cloudfront.amazonaws.com"},
            "Action": "s3:GetObject",
            "Resource": f"arn:aws:s3:::{bucket_name}/*",
            "Condition": {
                "StringEquals": {
                    "AWS:SourceArn": f"arn:aws:cloudfront::{account_id}:distribution/{dist_id}"
                }
            },
        }],
    }
    s3_client.put_bucket_policy(Bucket=bucket_name, Policy=json.dumps(bucket_policy))

    print(f"  Created CloudFront distribution: https://{domain}")
    print(f"  (May take 5-10 minutes to fully deploy)")
    return dist_id, domain


def invalidate_cache(cf_client, distribution_id: str):
    """Invalidate CloudFront cache after deploy."""
    cf_client.create_invalidation(
        DistributionId=distribution_id,
        InvalidationBatch={
            "Paths": {"Quantity": 1, "Items": ["/*"]},
            "CallerReference": str(int(time.time())),
        },
    )
    print("  Cache invalidation submitted")


def deploy(api_url: str):
    """Full deployment: build → S3 → CloudFront."""
    print("\n=== Deploying Frontend to S3 + CloudFront ===\n")

    bucket_name = get_bucket_name()
    session = get_session()
    s3_client = session.client("s3", region_name=REGION)
    cf_client = session.client("cloudfront", region_name=REGION)

    # Step 1: Build
    print("[1/4] Building React application...")
    build_ui(api_url)

    # Step 2: S3
    print("[2/4] Setting up S3 bucket...")
    create_s3_bucket(s3_client, bucket_name)

    # Step 3: Upload
    print("[3/4] Uploading to S3...")
    upload_dist(s3_client, bucket_name)

    # Step 4: CloudFront
    print("[4/4] Setting up CloudFront CDN...")
    dist_id, domain = create_cloudfront_distribution(cf_client, s3_client, bucket_name)
    invalidate_cache(cf_client, dist_id)

    # Save config
    config = {
        "bucket_name": bucket_name,
        "distribution_id": dist_id,
        "cloudfront_domain": domain,
        "url": f"https://{domain}",
        "api_url": api_url,
        "region": REGION,
    }
    CONFIG_PATH.write_text(json.dumps(config, indent=2))
    save_output("frontend", config)

    # Update Lambda CORS_ORIGIN env var so the API accepts requests from CloudFront
    try:
        lam = get_session().client("lambda", region_name=REGION)
        fn_config = lam.get_function_configuration(FunctionName="inv-mgmt-api")
        env = fn_config.get("Environment", {}).get("Variables", {})
        env["CORS_ORIGIN"] = f"https://{domain}"
        lam.update_function_configuration(
            FunctionName="inv-mgmt-api",
            Environment={"Variables": env},
        )
        print(f"  Updated Lambda CORS_ORIGIN -> https://{domain}")
    except Exception as e:
        print(f"  [warn] Could not update Lambda CORS_ORIGIN: {e}")
        print(f"  Set it manually: CORS_ORIGIN=https://{domain}")

    # Update S3 inbox CORS to allow uploads from the new CloudFront domain
    try:
        s3_inbox_config_path = PROJECT_ROOT / "deploy" / "s3_inbox_config.json"
        if s3_inbox_config_path.exists():
            s3_inbox = json.loads(s3_inbox_config_path.read_text())
            inbox_bucket = s3_inbox["bucket_name"]
            s3_for_cors = get_session().client("s3", region_name=REGION)
            origins = ["http://localhost:3000", "http://localhost:5173", f"https://{domain}"]
            s3_for_cors.put_bucket_cors(
                Bucket=inbox_bucket,
                CORSConfiguration={"CORSRules": [{
                    "AllowedHeaders": ["*"],
                    "AllowedMethods": ["PUT", "POST", "GET"],
                    "AllowedOrigins": origins,
                    "ExposeHeaders": ["ETag"],
                    "MaxAgeSeconds": 3600,
                }]},
            )
            print(f"  Updated S3 inbox CORS -> https://{domain}")
    except Exception as e:
        print(f"  [warn] Could not update S3 inbox CORS: {e}")

    print(f"\n{'='*50}")
    print(f"  Frontend deployed successfully!")
    print(f"  URL: https://{domain}")
    print(f"  API: {api_url}")
    print(f"  Config saved to: {CONFIG_PATH}")
    print(f"{'='*50}\n")


def teardown():
    """Remove all frontend resources."""
    print("\n=== Tearing down Frontend ===\n")

    bucket_name = get_bucket_name()
    session = get_session()
    s3_client = session.client("s3", region_name=REGION)
    cf_client = session.client("cloudfront", region_name=REGION)

    # Load config for distribution ID
    if CONFIG_PATH.exists():
        config = json.loads(CONFIG_PATH.read_text())
        dist_id = config.get("distribution_id")

        if dist_id:
            # Disable distribution first (required before deletion)
            try:
                dist = cf_client.get_distribution(Id=dist_id)
                etag = dist["ETag"]
                dist_config = dist["Distribution"]["DistributionConfig"]
                if dist_config["Enabled"]:
                    dist_config["Enabled"] = False
                    cf_client.update_distribution(
                        Id=dist_id, DistributionConfig=dist_config, IfMatch=etag
                    )
                    print(f"  Disabled CloudFront distribution: {dist_id}")
                    print("  (Deletion requires waiting ~15 min for disable to propagate)")
                    print("  Run --teardown again after distribution is fully disabled to delete it.")
                else:
                    # Try to delete
                    dist = cf_client.get_distribution(Id=dist_id)
                    cf_client.delete_distribution(Id=dist_id, IfMatch=dist["ETag"])
                    print(f"  Deleted CloudFront distribution: {dist_id}")
            except ClientError as e:
                print(f"  CloudFront cleanup: {e}")

    # Empty and delete S3 bucket
    try:
        paginator = s3_client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket_name):
            objects = page.get("Contents", [])
            if objects:
                s3_client.delete_objects(
                    Bucket=bucket_name,
                    Delete={"Objects": [{"Key": o["Key"]} for o in objects]},
                )
        s3_client.delete_bucket(Bucket=bucket_name)
        print(f"  Deleted S3 bucket: {bucket_name}")
    except ClientError as e:
        print(f"  S3 cleanup: {e}")

    # Remove config
    if CONFIG_PATH.exists():
        CONFIG_PATH.unlink()
        print(f"  Removed {CONFIG_PATH}")

    print("\n  Teardown complete.\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Deploy React UI to S3 + CloudFront")
    parser.add_argument(
        "--api-url",
        help="Production API URL (from deploy_lambda_api.py output)",
    )
    parser.add_argument("--teardown", action="store_true", help="Remove all resources")
    args = parser.parse_args()

    if args.teardown:
        teardown()
    else:
        # Try to get API URL from config if not provided
        api_url = args.api_url
        if not api_url and LAMBDA_CONFIG_PATH.exists():
            api_url = json.loads(LAMBDA_CONFIG_PATH.read_text()).get("api_url")
        if not api_url:
            print("ERROR: --api-url required (or run deploy_lambda_api.py first)")
            sys.exit(1)
        deploy(api_url)
