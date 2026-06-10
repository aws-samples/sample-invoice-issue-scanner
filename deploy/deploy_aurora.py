# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Deploy Aurora Serverless v2 (PostgreSQL 16) with pgvector support.

Usage:
    uv run python deploy/deploy_aurora.py              # Create cluster
    uv run python deploy/deploy_aurora.py --teardown   # Delete cluster
    uv run python deploy/deploy_aurora.py --status     # Check cluster status
"""

import argparse
import json
import secrets
import string
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import boto3
from botocore.exceptions import ClientError

from deploy_config import load_config, save_output, load_outputs, AWS_REGION, get_session

_cfg = load_config()
_aurora_cfg = _cfg.get("aurora", {})

CONFIG_FILE = Path(__file__).parent / "aurora_config.json"

CLUSTER_ID = _aurora_cfg.get("cluster_id", "inv-mgmt-cluster")
INSTANCE_ID = _aurora_cfg.get("instance_id", "inv-mgmt-instance-1")
DB_NAME = _aurora_cfg.get("database_name", "invoices")
SECRET_NAME = _cfg.get("secrets", {}).get("db_secret_name", "inv-mgmt-db-creds")
MASTER_USERNAME = _aurora_cfg.get("master_username", "invadmin")
ENGINE_VERSION = _aurora_cfg.get("engine_version", "16.4")
MIN_ACU = _aurora_cfg.get("min_acu", 0.5)
MAX_ACU = _aurora_cfg.get("max_acu", 2.0)


def generate_password(length=32):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def get_region():
    return AWS_REGION


def create_secret(sm_client, password, region):
    """Create Secrets Manager secret for DB credentials."""
    secret_value = json.dumps({
        "username": MASTER_USERNAME,
        "password": password,
        "dbname": DB_NAME,
    })

    try:
        response = sm_client.create_secret(
            Name=SECRET_NAME,
            Description="Aurora credentials for inv-mgmt PoC",
            SecretString=secret_value,
        )
        print(f"  Secret created: {response['ARN']}")
        return response["ARN"]
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceExistsException":
            sm_client.put_secret_value(SecretId=SECRET_NAME, SecretString=secret_value)
            response = sm_client.describe_secret(SecretId=SECRET_NAME)
            print(f"  Secret updated: {response['ARN']}")
            return response["ARN"]
        raise


def create_cluster(rds_client, password, region):
    """Create Aurora Serverless v2 cluster."""
    try:
        response = rds_client.create_db_cluster(
            DBClusterIdentifier=CLUSTER_ID,
            Engine="aurora-postgresql",
            EngineVersion=ENGINE_VERSION,
            DatabaseName=DB_NAME,
            MasterUsername=MASTER_USERNAME,
            MasterUserPassword=password,
            ServerlessV2ScalingConfiguration={
                "MinCapacity": MIN_ACU,
                "MaxCapacity": MAX_ACU,
            },
            StorageEncrypted=True,
            EnableHttpEndpoint=True,
        )
        print(f"  Cluster creating: {CLUSTER_ID}")
        return response["DBCluster"]["DBClusterArn"]
    except ClientError as e:
        if e.response["Error"]["Code"] == "DBClusterAlreadyExistsFault":
            print(f"  Cluster already exists: {CLUSTER_ID}")
            response = rds_client.describe_db_clusters(DBClusterIdentifier=CLUSTER_ID)
            return response["DBClusters"][0]["DBClusterArn"]
        raise


def create_instance(rds_client):
    """Create a Serverless v2 writer instance."""
    try:
        rds_client.create_db_instance(
            DBInstanceIdentifier=INSTANCE_ID,
            DBInstanceClass="db.serverless",
            Engine="aurora-postgresql",
            DBClusterIdentifier=CLUSTER_ID,
            PubliclyAccessible=True,
        )
        print(f"  Instance creating: {INSTANCE_ID}")
    except ClientError as e:
        if e.response["Error"]["Code"] == "DBInstanceAlreadyExists":
            print(f"  Instance already exists: {INSTANCE_ID}")
        else:
            raise


def wait_for_cluster(rds_client):
    """Wait until the cluster is available."""
    print("  Waiting for cluster to become available", end="", flush=True)
    for _ in range(60):
        response = rds_client.describe_db_clusters(DBClusterIdentifier=CLUSTER_ID)
        status = response["DBClusters"][0]["Status"]
        if status == "available":
            print(f"\n  Cluster available!")
            return response["DBClusters"][0]["Endpoint"]
        print(".", end="", flush=True)
        time.sleep(10)
    print(f"\n  WARNING: Cluster status is '{status}' after timeout. Check AWS console.")
    response = rds_client.describe_db_clusters(DBClusterIdentifier=CLUSTER_ID)
    return response["DBClusters"][0].get("Endpoint", "PENDING")


def _push_to_ssm(config: dict, region: str):
    """Push config to SSM Parameter Store for team sharing."""
    try:
        ssm = get_session().client("ssm", region_name=region)
        ssm.put_parameter(
            Name="/inv-mgmt/config/aurora",
            Value=json.dumps(config, indent=2),
            Type="String",
            Overwrite=True,
            Description="inv-mgmt Aurora config (auto-synced by deploy script)",
        )
        print(f"  Config synced to SSM: /inv-mgmt/config/aurora")
    except ClientError:
        print(f"  [warn] Could not sync to SSM (non-critical)")


def save_config(endpoint, secret_arn, cluster_arn, region):
    """Persist connection details to JSON config, outputs.yaml, and SSM."""
    config = {
        "cluster_endpoint": endpoint,
        "port": 5432,
        "database": DB_NAME,
        "secret_arn": secret_arn,
        "cluster_arn": cluster_arn,
        "cluster_id": CLUSTER_ID,
        "region": region,
    }
    CONFIG_FILE.write_text(json.dumps(config, indent=2))
    print(f"  Config saved: {CONFIG_FILE}")
    save_output("aurora", config)
    _push_to_ssm(config, region)


def allow_local_access(rds_client, ec2_client, region):
    """Add a security group rule allowing the deployer's public IP to reach Aurora on port 5432."""
    import urllib.request

    # Get deployer's public IP
    try:
        my_ip = urllib.request.urlopen("https://checkip.amazonaws.com", timeout=5).read().decode().strip()
    except Exception:
        print("  WARNING: Could not determine public IP. Add your IP manually to the Aurora SG.")
        return

    # Get Aurora's VPC security group
    cluster = rds_client.describe_db_clusters(DBClusterIdentifier=CLUSTER_ID)["DBClusters"][0]
    sg_ids = [sg["VpcSecurityGroupId"] for sg in cluster.get("VpcSecurityGroups", [])]
    if not sg_ids:
        print("  WARNING: No security group found on Aurora cluster.")
        return

    sg_id = sg_ids[0]
    cidr = f"{my_ip}/32"

    try:
        ec2_client.authorize_security_group_ingress(
            GroupId=sg_id,
            IpPermissions=[{
                "IpProtocol": "tcp",
                "FromPort": 5432,
                "ToPort": 5432,
                "IpRanges": [{"CidrIp": cidr, "Description": "Deployer laptop (auto-added)"}],
            }],
        )
        print(f"  Authorized {cidr} -> Aurora SG ({sg_id}) on port 5432")
    except ClientError as e:
        if "InvalidPermission.Duplicate" in str(e):
            print(f"  SG rule already exists for {cidr}")
        else:
            print(f"  WARNING: Could not add SG rule: {e}")


def deploy():
    """Full deployment flow."""
    region = get_region()
    print(f"\n=== Deploying Aurora Serverless v2 ({region}) ===\n")

    session = get_session()
    sm_client = session.client("secretsmanager", region_name=region)
    rds_client = session.client("rds", region_name=region)
    ec2_client = session.client("ec2", region_name=region)

    password = generate_password()

    print("[1/5] Creating Secrets Manager secret...")
    secret_arn = create_secret(sm_client, password, region)

    print("[2/5] Creating Aurora cluster...")
    cluster_arn = create_cluster(rds_client, password, region)

    print("[3/5] Creating Serverless v2 instance...")
    create_instance(rds_client)

    print("[4/5] Waiting for availability...")
    endpoint = wait_for_cluster(rds_client)

    print("[5/5] Allowing local access (your IP -> Aurora SG on port 5432)...")
    allow_local_access(rds_client, ec2_client, region)

    save_config(endpoint, secret_arn, cluster_arn, region)

    print(f"\n=== Deployment complete ===")
    print(f"  Endpoint: {endpoint}")
    print(f"  Database: {DB_NAME}")
    print(f"  Secret:   {secret_arn}")
    print(f"\n  Next step: uv run python db/seed/embed_and_seed.py --schema-only")


def teardown():
    """Delete all resources."""
    region = get_region()
    print(f"\n=== Tearing down Aurora resources ({region}) ===\n")

    session = get_session()
    rds_client = session.client("rds", region_name=region)
    sm_client = session.client("secretsmanager", region_name=region)

    try:
        print("[1/3] Deleting instance...")
        rds_client.delete_db_instance(
            DBInstanceIdentifier=INSTANCE_ID,
            SkipFinalSnapshot=True,
        )
        print(f"  Deleting: {INSTANCE_ID}")
    except ClientError as e:
        if e.response["Error"]["Code"] == "DBInstanceNotFound":
            print(f"  Instance not found (already deleted)")
        else:
            raise

    try:
        print("[2/3] Deleting cluster...")
        rds_client.delete_db_cluster(
            DBClusterIdentifier=CLUSTER_ID,
            SkipFinalSnapshot=True,
        )
        print(f"  Deleting: {CLUSTER_ID}")
    except ClientError as e:
        if e.response["Error"]["Code"] == "DBClusterNotFoundFault":
            print(f"  Cluster not found (already deleted)")
        else:
            raise

    try:
        print("[3/3] Deleting secret...")
        sm_client.delete_secret(
            SecretId=SECRET_NAME,
            ForceDeleteWithoutRecovery=True,
        )
        print(f"  Deleted: {SECRET_NAME}")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceNotFoundException":
            print(f"  Secret not found (already deleted)")
        else:
            raise

    if CONFIG_FILE.exists():
        CONFIG_FILE.unlink()
        print(f"  Removed: {CONFIG_FILE}")

    print(f"\n=== Teardown complete ===")


def status():
    """Check cluster status."""
    region = get_region()
    rds_client = get_session().client("rds", region_name=region)

    try:
        response = rds_client.describe_db_clusters(DBClusterIdentifier=CLUSTER_ID)
        cluster = response["DBClusters"][0]
        print(f"\n  Cluster:  {CLUSTER_ID}")
        print(f"  Status:   {cluster['Status']}")
        print(f"  Endpoint: {cluster.get('Endpoint', 'N/A')}")
        print(f"  Engine:   {cluster['Engine']} {cluster['EngineVersion']}")
    except ClientError as e:
        if e.response["Error"]["Code"] == "DBClusterNotFoundFault":
            print(f"\n  Cluster '{CLUSTER_ID}' does not exist.")
        else:
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Deploy/teardown Aurora Serverless v2")
    parser.add_argument("--teardown", action="store_true", help="Delete all resources")
    parser.add_argument("--status", action="store_true", help="Check cluster status")
    args = parser.parse_args()

    if args.teardown:
        teardown()
    elif args.status:
        status()
    else:
        deploy()
