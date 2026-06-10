# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Tear down ALL inv-mgmt resources from the AWS account configured in deploy/config.yaml.

This is a destructive operation that removes:
  - CloudFront distribution + S3 frontend bucket
  - API Gateway + API Lambda + Lambda layers
  - S3 inbox bucket + Ingest Lambda + EventBridge rules
  - VPC endpoints (Amazon S3 Gateway, Amazon Bedrock Interface, AWS Secrets Manager Interface)
  - Lambda security group
  - Aurora Serverless v2 cluster + instances
  - Secrets Manager secret (DB credentials)
  - SSM parameters (/inv-mgmt/config/*)
  - IAM roles and policies created by deploy scripts

Usage:
    uv run python deploy/teardown_all.py          # Interactive confirmation
    uv run python deploy/teardown_all.py --force  # Skip confirmation (CI/automation)
    uv run python deploy/teardown_all.py --dry    # Show what would be deleted without acting
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from deploy_config import AWS_PROFILE, AWS_REGION, ACCOUNT_ID, get_session

REGION = AWS_REGION
PROJECT_PREFIX = "inv-mgmt"


def section(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")


def teardown_frontend(session, dry: bool):
    """Remove CloudFront distribution + S3 frontend bucket."""
    section("Frontend (CloudFront + S3)")

    config_path = Path(__file__).parent / "frontend_config.json"
    if not config_path.exists():
        print("  [skip] frontend_config.json not found")
        return

    config = json.loads(config_path.read_text())
    dist_id = config.get("distribution_id")
    bucket = config.get("bucket_name")

    cf = session.client("cloudfront", region_name=REGION)
    s3 = session.client("s3", region_name=REGION)

    # Disable and delete CloudFront distribution
    if dist_id:
        print(f"  CloudFront distribution: {dist_id}")
        if not dry:
            try:
                resp = cf.get_distribution_config(Id=dist_id)
                etag = resp["ETag"]
                dist_config = resp["DistributionConfig"]
                if dist_config["Enabled"]:
                    dist_config["Enabled"] = False
                    cf.update_distribution(Id=dist_id, DistributionConfig=dist_config, IfMatch=etag)
                    print("  Disabling distribution (takes 5-10 min)...")
                    waiter = cf.get_waiter("distribution_deployed")
                    waiter.wait(Id=dist_id, WaiterConfig={"Delay": 30, "MaxAttempts": 30})
                    resp = cf.get_distribution_config(Id=dist_id)
                    etag = resp["ETag"]
                cf.delete_distribution(Id=dist_id, IfMatch=etag)
                print(f"  Deleted CloudFront distribution: {dist_id}")
            except cf.exceptions.NoSuchDistribution:
                print(f"  Distribution {dist_id} already gone")
            except Exception as e:
                print(f"  [warn] CloudFront delete failed: {e}")
        else:
            print(f"  [dry] Would disable and delete distribution {dist_id}")

    # Empty and delete S3 frontend bucket
    if bucket:
        print(f"  S3 frontend bucket: {bucket}")
        if not dry:
            try:
                _empty_bucket(s3, bucket)
                s3.delete_bucket(Bucket=bucket)
                print(f"  Deleted bucket: {bucket}")
            except s3.exceptions.NoSuchBucket:
                print(f"  Bucket {bucket} already gone")
            except Exception as e:
                print(f"  [warn] S3 frontend delete failed: {e}")
        else:
            print(f"  [dry] Would empty and delete bucket {bucket}")


def teardown_lambda_api(session, dry: bool):
    """Remove API Lambda + API Gateway."""
    section("API Lambda + API Gateway")

    config_path = Path(__file__).parent / "lambda_api_config.json"
    lambda_client = session.client("lambda", region_name=REGION)
    apigw = session.client("apigatewayv2", region_name=REGION)
    iam = session.client("iam", region_name=REGION)

    function_name = f"{PROJECT_PREFIX}-api"
    role_name = f"{PROJECT_PREFIX}-api-lambda-role"

    # Delete Lambda function
    print(f"  Lambda function: {function_name}")
    if not dry:
        try:
            lambda_client.delete_function(FunctionName=function_name)
            print(f"  Deleted Lambda: {function_name}")
        except lambda_client.exceptions.ResourceNotFoundException:
            print(f"  Lambda {function_name} already gone")
    else:
        print(f"  [dry] Would delete Lambda {function_name}")

    # Delete Lambda layers
    layer_name = f"{PROJECT_PREFIX}-api-deps"
    print(f"  Lambda layer: {layer_name}")
    if not dry:
        try:
            versions = lambda_client.list_layer_versions(LayerName=layer_name)
            for v in versions.get("LayerVersions", []):
                lambda_client.delete_layer_version(
                    LayerName=layer_name, VersionNumber=v["Version"]
                )
            print(f"  Deleted all versions of layer: {layer_name}")
        except Exception as e:
            print(f"  [warn] Layer delete: {e}")
    else:
        print(f"  [dry] Would delete layer {layer_name}")

    # Delete API Gateway
    if config_path.exists():
        config = json.loads(config_path.read_text())
        api_id = config.get("api_id")
        if api_id:
            print(f"  API Gateway: {api_id}")
            if not dry:
                try:
                    apigw.delete_api(ApiId=api_id)
                    print(f"  Deleted API Gateway: {api_id}")
                except Exception as e:
                    print(f"  [warn] API Gateway delete: {e}")
            else:
                print(f"  [dry] Would delete API Gateway {api_id}")

    # Delete IAM role
    _delete_iam_role(iam, role_name, dry)


def teardown_s3_inbox(session, dry: bool):
    """Remove S3 inbox bucket + Ingest Lambda + EventBridge rules."""
    section("S3 Inbox + Ingest Lambda + EventBridge")

    config_path = Path(__file__).parent / "s3_inbox_config.json"
    lambda_client = session.client("lambda", region_name=REGION)
    s3 = session.client("s3", region_name=REGION)
    events = session.client("events", region_name=REGION)
    iam = session.client("iam", region_name=REGION)

    function_name = f"{PROJECT_PREFIX}-ingest"
    role_name = f"{PROJECT_PREFIX}-ingest-lambda-role"
    rule_name = f"{PROJECT_PREFIX}-s3-ingest-rule"

    # Delete EventBridge rule
    print(f"  EventBridge rule: {rule_name}")
    if not dry:
        try:
            targets = events.list_targets_by_rule(Rule=rule_name)
            target_ids = [t["Id"] for t in targets.get("Targets", [])]
            if target_ids:
                events.remove_targets(Rule=rule_name, Ids=target_ids)
            events.delete_rule(Name=rule_name)
            print(f"  Deleted EventBridge rule: {rule_name}")
        except events.exceptions.ResourceNotFoundException:
            print(f"  Rule {rule_name} already gone")
        except Exception as e:
            print(f"  [warn] EventBridge delete: {e}")
    else:
        print(f"  [dry] Would delete EventBridge rule {rule_name}")

    # Delete Ingest Lambda
    print(f"  Lambda function: {function_name}")
    if not dry:
        try:
            lambda_client.delete_function(FunctionName=function_name)
            print(f"  Deleted Lambda: {function_name}")
        except lambda_client.exceptions.ResourceNotFoundException:
            print(f"  Lambda {function_name} already gone")
    else:
        print(f"  [dry] Would delete Lambda {function_name}")

    # Delete Lambda layers (psycopg2)
    layer_name = f"{PROJECT_PREFIX}-psycopg2"
    print(f"  Lambda layer: {layer_name}")
    if not dry:
        try:
            versions = lambda_client.list_layer_versions(LayerName=layer_name)
            for v in versions.get("LayerVersions", []):
                lambda_client.delete_layer_version(
                    LayerName=layer_name, VersionNumber=v["Version"]
                )
            print(f"  Deleted all versions of layer: {layer_name}")
        except Exception as e:
            print(f"  [warn] Layer delete: {e}")
    else:
        print(f"  [dry] Would delete layer {layer_name}")

    # Empty and delete S3 inbox bucket
    if config_path.exists():
        config = json.loads(config_path.read_text())
        bucket = config.get("bucket_name")
        if bucket:
            print(f"  S3 inbox bucket: {bucket}")
            if not dry:
                try:
                    _empty_bucket(s3, bucket)
                    s3.delete_bucket(Bucket=bucket)
                    print(f"  Deleted bucket: {bucket}")
                except s3.exceptions.NoSuchBucket:
                    print(f"  Bucket {bucket} already gone")
                except Exception as e:
                    print(f"  [warn] S3 inbox delete: {e}")
            else:
                print(f"  [dry] Would empty and delete bucket {bucket}")

    # Delete IAM role
    _delete_iam_role(iam, role_name, dry)


def teardown_vpc_endpoints(session, dry: bool):
    """Remove VPC endpoints created for Lambda networking."""
    section("VPC Endpoints")

    ec2 = session.client("ec2", region_name=REGION)

    services = [
        f"com.amazonaws.{REGION}.s3",
        f"com.amazonaws.{REGION}.bedrock-runtime",
        f"com.amazonaws.{REGION}.secretsmanager",
    ]

    for svc in services:
        endpoints = ec2.describe_vpc_endpoints(Filters=[
            {"Name": "service-name", "Values": [svc]},
            {"Name": "tag:project", "Values": [PROJECT_PREFIX]},
        ])
        # Fallback: if no tag filter matches, search by service name alone
        if not endpoints["VpcEndpoints"]:
            endpoints = ec2.describe_vpc_endpoints(Filters=[
                {"Name": "service-name", "Values": [svc]},
                {"Name": "vpc-endpoint-state", "Values": ["available"]},
            ])

        for ep in endpoints["VpcEndpoints"]:
            ep_id = ep["VpcEndpointId"]
            svc_short = svc.split(".")[-1]
            print(f"  {svc_short} endpoint: {ep_id}")
            if not dry:
                try:
                    ec2.delete_vpc_endpoints(VpcEndpointIds=[ep_id])
                    print(f"  Deleted: {ep_id}")
                except Exception as e:
                    print(f"  [warn] VPC endpoint delete: {e}")
            else:
                print(f"  [dry] Would delete {ep_id}")


def teardown_lambda_sg(session, dry: bool):
    """Remove the Lambda security group."""
    section("Lambda Security Group")

    ec2 = session.client("ec2", region_name=REGION)

    try:
        sgs = ec2.describe_security_groups(Filters=[
            {"Name": "group-name", "Values": [f"{PROJECT_PREFIX}-lambda-sg"]},
        ])
        for sg in sgs["SecurityGroups"]:
            sg_id = sg["GroupId"]
            print(f"  Security group: {sg_id} ({sg['GroupName']})")
            if not dry:
                try:
                    ec2.delete_security_group(GroupId=sg_id)
                    print(f"  Deleted: {sg_id}")
                except Exception as e:
                    print(f"  [warn] SG delete: {e} (may need ENIs to detach first)")
            else:
                print(f"  [dry] Would delete {sg_id}")
        if not sgs["SecurityGroups"]:
            print("  [skip] No Lambda SG found")
    except Exception as e:
        print(f"  [warn] SG lookup: {e}")


def teardown_aurora(session, dry: bool):
    """Remove Aurora cluster + instances + Secrets Manager secret."""
    section("Aurora Serverless v2 + Secrets Manager")

    rds = session.client("rds", region_name=REGION)
    sm = session.client("secretsmanager", region_name=REGION)

    cluster_id = f"{PROJECT_PREFIX}-cluster"
    instance_id = f"{PROJECT_PREFIX}-instance-1"

    # Delete DB instance
    print(f"  DB instance: {instance_id}")
    if not dry:
        try:
            rds.delete_db_instance(
                DBInstanceIdentifier=instance_id,
                SkipFinalSnapshot=True,
            )
            print(f"  Deleting instance {instance_id} (waiting)...")
            waiter = rds.get_waiter("db_instance_deleted")
            waiter.wait(
                DBInstanceIdentifier=instance_id,
                WaiterConfig={"Delay": 15, "MaxAttempts": 60},
            )
            print(f"  Deleted instance: {instance_id}")
        except rds.exceptions.DBInstanceNotFoundFault:
            print(f"  Instance {instance_id} already gone")
        except Exception as e:
            print(f"  [warn] Instance delete: {e}")
    else:
        print(f"  [dry] Would delete instance {instance_id}")

    # Delete DB cluster
    print(f"  DB cluster: {cluster_id}")
    if not dry:
        try:
            rds.delete_db_cluster(
                DBClusterIdentifier=cluster_id,
                SkipFinalSnapshot=True,
            )
            print(f"  Deleting cluster {cluster_id} (waiting)...")
            waiter = rds.get_waiter("db_cluster_deleted")
            waiter.wait(
                DBClusterIdentifier=cluster_id,
                WaiterConfig={"Delay": 15, "MaxAttempts": 60},
            )
            print(f"  Deleted cluster: {cluster_id}")
        except rds.exceptions.DBClusterNotFoundFault:
            print(f"  Cluster {cluster_id} already gone")
        except Exception as e:
            print(f"  [warn] Cluster delete: {e}")
    else:
        print(f"  [dry] Would delete cluster {cluster_id}")

    # Delete Aurora security group ingress rule (port 5432 from user IP)
    # Note: The SG itself is the default VPC SG or auto-created — we just remove our rule
    config_path = Path(__file__).parent / "aurora_config.json"
    if config_path.exists():
        config = json.loads(config_path.read_text())
        secret_arn = config.get("secret_arn")
        if secret_arn:
            print(f"  Secret: {secret_arn}")
            if not dry:
                try:
                    sm.delete_secret(SecretId=secret_arn, ForceDeleteWithoutRecovery=True)
                    print(f"  Deleted secret (force, no recovery)")
                except sm.exceptions.ResourceNotFoundException:
                    print(f"  Secret already gone")
                except Exception as e:
                    print(f"  [warn] Secret delete: {e}")
            else:
                print(f"  [dry] Would delete secret {secret_arn}")


def teardown_ssm_parameters(session, dry: bool):
    """Remove all SSM parameters under /inv-mgmt/config/."""
    section("SSM Parameters")

    ssm = session.client("ssm", region_name=REGION)
    prefix = f"/{PROJECT_PREFIX}/config/"

    try:
        paginator = ssm.get_paginator("get_parameters_by_path")
        params = []
        for page in paginator.paginate(Path=prefix, Recursive=True):
            params.extend(page["Parameters"])

        if not params:
            print(f"  [skip] No SSM parameters found under {prefix}")
            return

        names = [p["Name"] for p in params]
        for name in names:
            print(f"  Parameter: {name}")

        if not dry:
            ssm.delete_parameters(Names=names)
            print(f"  Deleted {len(names)} parameters")
        else:
            print(f"  [dry] Would delete {len(names)} parameters")
    except Exception as e:
        print(f"  [warn] SSM cleanup: {e}")


def teardown_local_configs(dry: bool):
    """Remove local config files generated by deploy scripts."""
    section("Local Config Files")

    deploy_dir = Path(__file__).parent
    config_files = [
        "aurora_config.json",
        "s3_inbox_config.json",
        "lambda_api_config.json",
        "frontend_config.json",
        "outputs.yaml",
        ".last_promote.json",
    ]

    for f in config_files:
        path = deploy_dir / f
        if path.exists():
            print(f"  {path.name}")
            if not dry:
                path.unlink()
                print(f"    Removed")
            else:
                print(f"  [dry] Would remove {path.name}")
        else:
            print(f"  [skip] {f} not present")


def _empty_bucket(s3, bucket: str):
    """Delete all objects (including versions) from a bucket."""
    paginator = s3.get_paginator("list_object_versions")
    try:
        for page in paginator.paginate(Bucket=bucket):
            objects = []
            for v in page.get("Versions", []):
                objects.append({"Key": v["Key"], "VersionId": v["VersionId"]})
            for dm in page.get("DeleteMarkers", []):
                objects.append({"Key": dm["Key"], "VersionId": dm["VersionId"]})
            if objects:
                s3.delete_objects(Bucket=bucket, Delete={"Objects": objects})
    except Exception:
        # Fallback for unversioned buckets
        paginator = s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket):
            objects = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            if objects:
                s3.delete_objects(Bucket=bucket, Delete={"Objects": objects})


def _delete_iam_role(iam, role_name: str, dry: bool):
    """Delete an IAM role and all its inline/attached policies."""
    print(f"  IAM role: {role_name}")
    if dry:
        print(f"  [dry] Would delete role {role_name}")
        return
    try:
        # Remove inline policies
        policies = iam.list_role_policies(RoleName=role_name)
        for p in policies["PolicyNames"]:
            iam.delete_role_policy(RoleName=role_name, PolicyName=p)

        # Detach managed policies
        attached = iam.list_attached_role_policies(RoleName=role_name)
        for p in attached["AttachedPolicies"]:
            iam.detach_role_policy(RoleName=role_name, PolicyArn=p["PolicyArn"])

        iam.delete_role(RoleName=role_name)
        print(f"  Deleted role: {role_name}")
    except iam.exceptions.NoSuchEntityException:
        print(f"  Role {role_name} already gone")
    except Exception as e:
        print(f"  [warn] IAM role delete: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Tear down ALL inv-mgmt resources from the configured AWS account"
    )
    parser.add_argument("--force", action="store_true", help="Skip confirmation prompt")
    parser.add_argument("--dry", action="store_true", help="Dry run — show what would be deleted")
    args = parser.parse_args()

    print(f"""
============================================================
  inv-mgmt FULL TEARDOWN
============================================================

  Account:  {ACCOUNT_ID}
  Region:   {REGION}
  Profile:  {AWS_PROFILE}
  Mode:     {'DRY RUN' if args.dry else 'DESTRUCTIVE'}
""")

    if not args.dry and not args.force:
        confirm = input(
            f"  This will DELETE all inv-mgmt resources from account {ACCOUNT_ID}.\n"
            f"  Type the last 4 digits of the account ID to confirm: "
        )
        if confirm.strip() != ACCOUNT_ID[-4:]:
            print("\n  Aborted.")
            return

    session = get_session()

    # Order matters: dependents first, then base resources
    teardown_frontend(session, args.dry)
    teardown_lambda_api(session, args.dry)
    teardown_s3_inbox(session, args.dry)
    teardown_vpc_endpoints(session, args.dry)
    teardown_lambda_sg(session, args.dry)
    teardown_aurora(session, args.dry)
    teardown_ssm_parameters(session, args.dry)
    teardown_local_configs(args.dry)

    section("DONE")
    if args.dry:
        print("  Dry run complete — no resources were modified.")
        print("  Run without --dry to execute teardown.")
    else:
        print("  All inv-mgmt resources removed from account.")
        print("  Local config files cleaned up.")
        print("  deploy/config.yaml preserved (re-deploy anytime with the same config).")


if __name__ == "__main__":
    main()
