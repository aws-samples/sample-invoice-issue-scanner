# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Deploy S3 inbox bucket with EventBridge-triggered Lambda for invoice ingestion.

Creates:
- S3 bucket with input/ and processed/ prefixes
- EventBridge enabled on the bucket
- EventBridge rule filtering for input/*.json
- Lambda function (ingest_handler) as the rule target
- IAM role with Amazon S3, Amazon Aurora, Amazon Bedrock, AWS Secrets Manager permissions

Saves config to deploy/s3_inbox_config.json.

Usage:
    uv run python deploy/deploy_s3_inbox.py
    uv run python deploy/deploy_s3_inbox.py --teardown
"""

import argparse
import io
import json
import sys
import time
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from pipeline.config import EMBEDDING_MODEL_ID, LLM_MODEL_ID, load_aurora_config
from deploy_config import load_config, save_output, get_session

_cfg = load_config()
_s3_cfg = _cfg.get("s3_inbox", {})
_lambda_cfg = _cfg.get("lambda", {})

AWS_REGION = _cfg.get("aws", {}).get("region", "us-west-2")
CONFIG_PATH = Path(__file__).parent / "s3_inbox_config.json"
AURORA_CONFIG_PATH = Path(__file__).parent / "aurora_config.json"
BUCKET_PREFIX = _s3_cfg.get("bucket_prefix", "inv-mgmt-inbox")
LAMBDA_NAME = _lambda_cfg.get("ingest_function_name", "inv-mgmt-ingest")
RULE_NAME = f"{BUCKET_PREFIX}-trigger"
ROLE_NAME = f"{LAMBDA_NAME}-role"


def get_account_id():
    return get_session().client("sts", region_name=AWS_REGION).get_caller_identity()["Account"]


def create_lambda_package():
    """Package ingest_handler.py into a zip."""
    handler_path = Path(__file__).parent.parent / "lambda" / "ingest_handler.py"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(handler_path, "ingest_handler.py")
    return buf.getvalue()


def create_iam_role(iam, account_id):
    """Create IAM role for the ingest Lambda."""
    trust_policy = {
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "lambda.amazonaws.com"},
            "Action": "sts:AssumeRole",
        }],
    }

    try:
        role = iam.create_role(
            RoleName=ROLE_NAME,
            AssumeRolePolicyDocument=json.dumps(trust_policy),
            Description="IAM role for inv-mgmt S3 ingest Lambda",
        )
        role_arn = role["Role"]["Arn"]
        print(f"[IAM] Created role: {ROLE_NAME}")
    except ClientError as e:
        if e.response["Error"]["Code"] == "EntityAlreadyExists":
            role_arn = f"arn:aws:iam::{account_id}:role/{ROLE_NAME}"
            print(f"[IAM] Role already exists: {ROLE_NAME}")
        else:
            raise

    # Attach policies
    policies = [
        "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
        "arn:aws:iam::aws:policy/AmazonS3FullAccess",
        "arn:aws:iam::aws:policy/SecretsManagerReadWrite",
        "arn:aws:iam::aws:policy/AmazonBedrockFullAccess",
    ]

    # Inline policy for Aurora (RDS Data) + VPC networking (ENI management)
    inline_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["rds-db:connect", "rds:DescribeDBClusters"],
                "Resource": f"arn:aws:rds:{AWS_REGION}:*:cluster:inv-mgmt-*",
            },
            {
                "Effect": "Allow",
                "Action": [
                    "ec2:CreateNetworkInterface",
                    "ec2:DescribeNetworkInterfaces",
                    "ec2:DeleteNetworkInterface",
                    "ec2:AssignPrivateIpAddresses",
                    "ec2:UnassignPrivateIpAddresses",
                ],
                "Resource": "*",
            },
        ],
    }

    for policy_arn in policies:
        try:
            iam.attach_role_policy(RoleName=ROLE_NAME, PolicyArn=policy_arn)
        except ClientError:
            pass

    try:
        iam.put_role_policy(
            RoleName=ROLE_NAME,
            PolicyName="aurora-vpc-access",
            PolicyDocument=json.dumps(inline_policy),
        )
    except ClientError:
        pass

    return role_arn


def get_aurora_vpc_config():
    """Look up the VPC, subnets, and security groups used by Aurora."""
    aurora_config = json.loads(AURORA_CONFIG_PATH.read_text()) if AURORA_CONFIG_PATH.exists() else {}
    cluster_id = aurora_config.get("cluster_id", "inv-mgmt-cluster")
    region = aurora_config.get("region", AWS_REGION)

    session = get_session()
    rds = session.client("rds", region_name=region)
    ec2 = session.client("ec2", region_name=region)

    cluster = rds.describe_db_clusters(DBClusterIdentifier=cluster_id)["DBClusters"][0]
    vpc_sg_ids = [sg["VpcSecurityGroupId"] for sg in cluster.get("VpcSecurityGroups", [])]

    # Get VPC ID from the first security group
    if vpc_sg_ids:
        sg_info = ec2.describe_security_groups(GroupIds=vpc_sg_ids[:1])
        vpc_id = sg_info["SecurityGroups"][0]["VpcId"]
    else:
        raise RuntimeError("Cannot determine VPC from Aurora cluster")

    # Get all subnets in the VPC
    subnets = ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vpc_id]}])
    subnet_ids = [s["SubnetId"] for s in subnets["Subnets"]]

    return vpc_id, subnet_ids, vpc_sg_ids


def create_lambda_sg(ec2, vpc_id):
    """Create a security group for the Lambda function in Aurora's VPC."""
    sg_name = "inv-mgmt-ingest-lambda-sg"
    try:
        resp = ec2.create_security_group(
            GroupName=sg_name,
            Description="SG for inv-mgmt ingest Lambda (VPC-attached)",
            VpcId=vpc_id,
        )
        sg_id = resp["GroupId"]
        # Allow all outbound (needed for Amazon Aurora, Amazon Bedrock, Amazon S3, AWS Secrets Manager)
        # Default SGs already have allow-all egress; ignore duplicate
        try:
            ec2.authorize_security_group_egress(
                GroupId=sg_id,
                IpPermissions=[{"IpProtocol": "-1", "FromPort": -1, "ToPort": -1, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]}],
            )
        except ClientError as egress_err:
            if "InvalidPermission.Duplicate" not in str(egress_err):
                raise
        print(f"[EC2] Created Lambda SG: {sg_id}")
        return sg_id
    except ClientError as e:
        if e.response["Error"]["Code"] == "InvalidGroup.Duplicate":
            sgs = ec2.describe_security_groups(Filters=[
                {"Name": "group-name", "Values": [sg_name]},
                {"Name": "vpc-id", "Values": [vpc_id]},
            ])
            sg_id = sgs["SecurityGroups"][0]["GroupId"]
            print(f"[EC2] Lambda SG already exists: {sg_id}")
            return sg_id
        raise


def authorize_lambda_to_aurora(ec2, aurora_sg_id, lambda_sg_id):
    """Allow Lambda SG to connect to Aurora on port 5432."""
    try:
        ec2.authorize_security_group_ingress(
            GroupId=aurora_sg_id,
            IpPermissions=[{
                "IpProtocol": "tcp",
                "FromPort": 5432,
                "ToPort": 5432,
                "UserIdGroupPairs": [{"GroupId": lambda_sg_id}],
            }],
        )
        print(f"[EC2] Authorized Lambda SG -> Aurora SG on port 5432")
    except ClientError as e:
        if "InvalidPermission.Duplicate" in str(e):
            print(f"[EC2] Lambda -> Aurora SG rule already exists")
        else:
            raise


def create_psycopg2_layer(lam):
    """Create a Lambda layer with psycopg2-binary for Python 3.12."""
    layer_name = "inv-mgmt-psycopg2"

    # Check if layer already exists
    try:
        versions = lam.list_layer_versions(LayerName=layer_name, MaxItems=1)
        if versions.get("LayerVersions"):
            layer_arn = versions["LayerVersions"][0]["LayerVersionArn"]
            print(f"[Lambda] Layer already exists: {layer_arn}")
            return layer_arn
    except ClientError:
        pass

    # Build the layer zip with psycopg2-binary
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        pkg_dir = Path(tmpdir) / "python"
        pkg_dir.mkdir()
        subprocess.run(
            ["pip", "install", "psycopg2-binary", "-t", str(pkg_dir), "--quiet",
             "--platform", "manylinux2014_x86_64", "--only-binary=:all:", "--python-version", "3.12"],
            check=True,
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in pkg_dir.rglob("*"):
                if f.is_file():
                    zf.write(f, f"python/{f.relative_to(pkg_dir)}")
        layer_zip = buf.getvalue()

    resp = lam.publish_layer_version(
        LayerName=layer_name,
        Description="psycopg2-binary for Python 3.12 (x86_64)",
        Content={"ZipFile": layer_zip},
        CompatibleRuntimes=["python3.12"],
        CompatibleArchitectures=["x86_64"],
    )
    layer_arn = resp["LayerVersionArn"]
    print(f"[Lambda] Published layer: {layer_arn}")
    return layer_arn


def ensure_vpc_endpoints(ec2, vpc_id, subnet_ids, lambda_sg_id, route_table_ids=None):
    """Create VPC endpoints needed for Lambda to reach AWS services from within VPC."""
    # S3 Gateway endpoint
    s3_endpoint_service = f"com.amazonaws.{AWS_REGION}.s3"
    existing = ec2.describe_vpc_endpoints(Filters=[
        {"Name": "vpc-id", "Values": [vpc_id]},
        {"Name": "service-name", "Values": [s3_endpoint_service]},
    ])
    if not existing["VpcEndpoints"]:
        if not route_table_ids:
            rtbs = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vpc_id]}])
            route_table_ids = [rt["RouteTableId"] for rt in rtbs["RouteTables"]]
        ec2.create_vpc_endpoint(
            VpcId=vpc_id,
            ServiceName=s3_endpoint_service,
            VpcEndpointType="Gateway",
            RouteTableIds=route_table_ids,
        )
        print(f"[VPC] Created S3 Gateway endpoint")
    else:
        print(f"[VPC] S3 Gateway endpoint already exists")

    # Interface endpoints: Amazon Bedrock Runtime + AWS Secrets Manager
    interface_services = [
        f"com.amazonaws.{AWS_REGION}.bedrock-runtime",
        f"com.amazonaws.{AWS_REGION}.secretsmanager",
    ]
    for svc in interface_services:
        existing = ec2.describe_vpc_endpoints(Filters=[
            {"Name": "vpc-id", "Values": [vpc_id]},
            {"Name": "service-name", "Values": [svc]},
        ])
        if not existing["VpcEndpoints"]:
            ec2.create_vpc_endpoint(
                VpcId=vpc_id,
                ServiceName=svc,
                VpcEndpointType="Interface",
                SubnetIds=subnet_ids,
                SecurityGroupIds=[lambda_sg_id],
                PrivateDnsEnabled=True,
            )
            svc_short = svc.split(".")[-1]
            print(f"[VPC] Created {svc_short} Interface endpoint")
        else:
            svc_short = svc.split(".")[-1]
            print(f"[VPC] {svc_short} Interface endpoint already exists")

    # Allow HTTPS inbound on the Lambda SG (needed for VPC Interface endpoints)
    try:
        ec2.authorize_security_group_ingress(
            GroupId=lambda_sg_id,
            IpPermissions=[{
                "IpProtocol": "tcp",
                "FromPort": 443,
                "ToPort": 443,
                "UserIdGroupPairs": [{"GroupId": lambda_sg_id}],
            }],
        )
        print(f"[VPC] Allowed HTTPS (443) inbound on Lambda SG for VPC endpoints")
    except ClientError as e:
        if "InvalidPermission.Duplicate" not in str(e):
            raise


def deploy():
    account_id = get_account_id()
    bucket_name = f"{BUCKET_PREFIX}-{account_id}-{AWS_REGION}"

    session = get_session()
    s3 = session.client("s3", region_name=AWS_REGION)
    lam = session.client("lambda", region_name=AWS_REGION)
    events = session.client("events", region_name=AWS_REGION)
    iam = session.client("iam", region_name=AWS_REGION)
    ec2 = session.client("ec2", region_name=AWS_REGION)

    # --- S3 Bucket ---
    print(f"[S3] Creating bucket: {bucket_name}")
    try:
        if AWS_REGION == "us-east-1":
            s3.create_bucket(Bucket=bucket_name)
        else:
            s3.create_bucket(
                Bucket=bucket_name,
                CreateBucketConfiguration={"LocationConstraint": AWS_REGION},
            )
    except ClientError as e:
        if e.response["Error"]["Code"] in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
            print(f"[S3] Bucket already exists: {bucket_name}")
        else:
            raise

    for prefix in ("input/", "processed/"):
        s3.put_object(Bucket=bucket_name, Key=prefix, Body=b"")

    s3.put_public_access_block(
        Bucket=bucket_name,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )

    # Server-side encryption (SSE-S3)
    s3.put_bucket_encryption(
        Bucket=bucket_name,
        ServerSideEncryptionConfiguration={
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
        },
    )
    print("[S3] Server-side encryption enabled (SSE-S3)")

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
    s3.put_bucket_policy(Bucket=bucket_name, Policy=json.dumps(tls_policy))
    print("[S3] TLS-only bucket policy applied")

    # Enable bucket versioning
    s3.put_bucket_versioning(
        Bucket=bucket_name,
        VersioningConfiguration={"Status": "Enabled"},
    )
    print("[S3] Versioning enabled")

    # CORS for browser-based presigned URL uploads
    cors_origins = [
        "http://localhost:3000",
        "http://localhost:5173",
    ]
    frontend_config_path = Path(__file__).parent / "frontend_config.json"
    if frontend_config_path.exists():
        fc = json.loads(frontend_config_path.read_text())
        if fc.get("url"):
            cors_origins.append(fc["url"])

    s3.put_bucket_cors(
        Bucket=bucket_name,
        CORSConfiguration={
            "CORSRules": [{
                "AllowedHeaders": ["*"],
                "AllowedMethods": ["PUT", "POST", "GET"],
                "AllowedOrigins": cors_origins,
                "ExposeHeaders": ["ETag"],
                "MaxAgeSeconds": 3600,
            }]
        },
    )
    print(f"[S3] CORS configured for browser uploads ({len(cors_origins)} origins)")

    # Enable EventBridge notifications on the bucket
    s3.put_bucket_notification_configuration(
        Bucket=bucket_name,
        NotificationConfiguration={"EventBridgeConfiguration": {}},
    )
    print("[S3] EventBridge notifications enabled")

    # --- IAM Role ---
    role_arn = create_iam_role(iam, account_id)
    print("[IAM] Waiting for role propagation...")
    time.sleep(10)

    # --- VPC Configuration (Lambda must be in same VPC as Aurora) ---
    print("[VPC] Looking up Aurora VPC configuration...")
    vpc_id, subnet_ids, aurora_sg_ids = get_aurora_vpc_config()
    print(f"[VPC] Aurora VPC: {vpc_id} ({len(subnet_ids)} subnets)")

    lambda_sg_id = create_lambda_sg(ec2, vpc_id)
    if aurora_sg_ids:
        authorize_lambda_to_aurora(ec2, aurora_sg_ids[0], lambda_sg_id)

    # --- VPC Endpoints (Lambda in VPC needs these to reach AWS services) ---
    ensure_vpc_endpoints(ec2, vpc_id, subnet_ids, lambda_sg_id)

    # --- psycopg2 Lambda Layer ---
    psycopg2_layer_arn = create_psycopg2_layer(lam)

    # --- Lambda Function ---
    print(f"[Lambda] Deploying: {LAMBDA_NAME}")
    zip_bytes = create_lambda_package()

    # Load Aurora config for env vars
    aurora_config = json.loads(AURORA_CONFIG_PATH.read_text()) if AURORA_CONFIG_PATH.exists() else {}

    env_vars = {
        "AURORA_SECRET_ARN": aurora_config.get("secret_arn", ""),
        "AURORA_CLUSTER_ENDPOINT": aurora_config.get("cluster_endpoint", ""),
        "AURORA_PORT": str(aurora_config.get("port", 5432)),
        "AURORA_DATABASE": aurora_config.get("database", "invoices"),
        "AWS_REGION_NAME": AWS_REGION,
        "EMBEDDING_MODEL_ID": EMBEDDING_MODEL_ID,
        "LLM_MODEL_ID": LLM_MODEL_ID,
        "S3_PROCESSED_PREFIX": "processed/",
    }

    vpc_config = {
        "SubnetIds": subnet_ids,
        "SecurityGroupIds": [lambda_sg_id],
    }

    def _wait_for_active():
        for _ in range(30):
            resp = lam.get_function(FunctionName=LAMBDA_NAME)
            state = resp["Configuration"]["State"]
            last_status = resp["Configuration"].get("LastUpdateStatus", "Successful")
            if state == "Active" and last_status == "Successful":
                return
            time.sleep(2)

    try:
        lam.create_function(
            FunctionName=LAMBDA_NAME,
            Runtime="python3.12",
            Role=role_arn,
            Handler="ingest_handler.lambda_handler",
            Code={"ZipFile": zip_bytes},
            Timeout=900,
            MemorySize=512,
            Environment={"Variables": env_vars},
            Layers=[psycopg2_layer_arn],
            VpcConfig=vpc_config,
        )
        print(f"[Lambda] Created: {LAMBDA_NAME} (VPC-attached)")
        _wait_for_active()
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceConflictException":
            _wait_for_active()
            lam.update_function_code(FunctionName=LAMBDA_NAME, ZipFile=zip_bytes)
            _wait_for_active()
            lam.update_function_configuration(
                FunctionName=LAMBDA_NAME,
                Environment={"Variables": env_vars},
                Timeout=900,
                MemorySize=512,
                Layers=[psycopg2_layer_arn],
                VpcConfig=vpc_config,
            )
            _wait_for_active()
            print(f"[Lambda] Updated: {LAMBDA_NAME} (VPC-attached)")
        else:
            raise

    # Get Lambda ARN
    lambda_arn = lam.get_function(FunctionName=LAMBDA_NAME)["Configuration"]["FunctionArn"]

    # --- EventBridge Rule ---
    print(f"[EventBridge] Creating rule: {RULE_NAME}")
    event_pattern = {
        "source": ["aws.s3"],
        "detail-type": ["Object Created"],
        "detail": {
            "bucket": {"name": [bucket_name]},
            "object": {"key": [{"prefix": "input/"}]},
        },
    }

    events.put_rule(
        Name=RULE_NAME,
        EventPattern=json.dumps(event_pattern),
        State="ENABLED",
        Description="Trigger ingest Lambda when JSON lands in S3 input/",
    )

    # Allow EventBridge to invoke Lambda
    try:
        lam.add_permission(
            FunctionName=LAMBDA_NAME,
            StatementId="EventBridgeInvoke",
            Action="lambda:InvokeFunction",
            Principal="events.amazonaws.com",
            SourceArn=f"arn:aws:events:{AWS_REGION}:{account_id}:rule/{RULE_NAME}",
        )
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceConflictException":
            raise

    # Set Lambda as the target
    events.put_targets(
        Rule=RULE_NAME,
        Targets=[{"Id": "ingest-lambda", "Arn": lambda_arn}],
    )
    print("[EventBridge] Rule -> Lambda target configured")

    # --- Save config ---
    config = {
        "bucket_name": bucket_name,
        "region": AWS_REGION,
        "input_prefix": "input/",
        "processed_prefix": "processed/",
        "lambda_name": LAMBDA_NAME,
        "lambda_arn": lambda_arn,
        "rule_name": RULE_NAME,
        "role_name": ROLE_NAME,
        "lambda_sg_id": lambda_sg_id,
        "vpc_id": vpc_id,
    }
    CONFIG_PATH.write_text(json.dumps(config, indent=2))
    save_output("s3_inbox", config)
    print(f"[Config] Saved to {CONFIG_PATH}")

    # Sync to SSM for team sharing
    try:
        ssm = get_session().client("ssm", region_name=AWS_REGION)
        ssm.put_parameter(
            Name="/inv-mgmt/config/s3-inbox",
            Value=json.dumps(config, indent=2),
            Type="String",
            Overwrite=True,
            Description="inv-mgmt S3 inbox config (auto-synced by deploy script)",
        )
        print(f"[SSM] Config synced to /inv-mgmt/config/s3-inbox")
    except ClientError:
        print(f"[SSM] Could not sync to SSM (non-critical)")

    print(f"\n[OK] S3 inbox with event-driven ingestion ready.")
    print(f"     Upload:  aws s3 cp invoice.json s3://{bucket_name}/input/")
    print(f"     Monitor: aws logs tail /aws/lambda/{LAMBDA_NAME} --follow")


def teardown():
    if not CONFIG_PATH.exists():
        print("[Teardown] No config found — nothing to remove.")
        return

    config = json.loads(CONFIG_PATH.read_text())
    bucket_name = config["bucket_name"]
    region = config["region"]

    session = get_session()
    s3 = session.resource("s3", region_name=region)
    lam = session.client("lambda", region_name=region)
    events = session.client("events", region_name=region)
    iam = session.client("iam", region_name=region)

    # Remove EventBridge rule + targets
    rule_name = config.get("rule_name", RULE_NAME)
    try:
        events.remove_targets(Rule=rule_name, Ids=["ingest-lambda"])
        events.delete_rule(Name=rule_name)
        print(f"[EventBridge] Deleted rule: {rule_name}")
    except ClientError:
        pass

    # Delete Lambda
    lambda_name = config.get("lambda_name", LAMBDA_NAME)
    try:
        lam.delete_function(FunctionName=lambda_name)
        print(f"[Lambda] Deleted: {lambda_name}")
    except ClientError:
        pass

    # Delete IAM role
    role_name = config.get("role_name", ROLE_NAME)
    try:
        # Detach policies
        for policy in iam.list_attached_role_policies(RoleName=role_name).get("AttachedPolicies", []):
            iam.detach_role_policy(RoleName=role_name, PolicyArn=policy["PolicyArn"])
        # Delete inline policies
        for name in iam.list_role_policies(RoleName=role_name).get("PolicyNames", []):
            iam.delete_role_policy(RoleName=role_name, PolicyName=name)
        iam.delete_role(RoleName=role_name)
        print(f"[IAM] Deleted role: {role_name}")
    except ClientError:
        pass

    # Empty and delete bucket
    bucket = s3.Bucket(bucket_name)
    print(f"[S3] Emptying bucket: {bucket_name}")
    bucket.objects.all().delete()
    bucket.delete()
    print(f"[S3] Deleted bucket: {bucket_name}")

    CONFIG_PATH.unlink()
    print("[OK] All inbox resources removed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Deploy S3 inbox with EventBridge → Lambda ingestion")
    parser.add_argument("--teardown", action="store_true", help="Remove all inbox resources")
    args = parser.parse_args()

    if args.teardown:
        teardown()
    else:
        deploy()
