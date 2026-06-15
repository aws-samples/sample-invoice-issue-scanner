# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Deploy FastAPI application as AWS Lambda (zip) + API Gateway (HTTP API).

Creates:
  - Lambda function (zip package with dependencies)
  - Lambda Layer (psycopg2-binary for Linux)
  - API Gateway HTTP API with Lambda proxy integration
  - IAM role with Amazon Bedrock, AWS Secrets Manager, Amazon RDS access

Usage:
    uv run python deploy/deploy_lambda_api.py
    uv run python deploy/deploy_lambda_api.py --teardown

Prerequisites:
    - pip installed (for packaging dependencies)
    - Aurora deployed (deploy/aurora_config.json exists)
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import boto3
from botocore.exceptions import ClientError

from deploy_config import load_config, save_output, AWS_REGION, get_session

_cfg = load_config()
_lambda_cfg = _cfg.get("lambda", {})

PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_PATH = PROJECT_ROOT / "deploy" / "lambda_api_config.json"
AURORA_CONFIG_PATH = PROJECT_ROOT / "deploy" / "aurora_config.json"
BUILD_DIR = PROJECT_ROOT / "deploy" / ".build"
ZIP_PATH = PROJECT_ROOT / "deploy" / "function.zip"
LAYER_ZIP_PATH = PROJECT_ROOT / "deploy" / "layer.zip"

FUNCTION_NAME = _lambda_cfg.get("api_function_name", "inv-mgmt-api")
LAYER_NAME = f"{FUNCTION_NAME}-deps"
API_NAME = FUNCTION_NAME
ROLE_NAME = f"{FUNCTION_NAME}-lambda-role"
REGION = AWS_REGION
MEMORY_MB = _lambda_cfg.get("api_memory_mb", 1024)
TIMEOUT_SECONDS = _lambda_cfg.get("api_timeout_seconds", 60)
RUNTIME = _lambda_cfg.get("runtime", "python3.12")


def get_account_id() -> str:
    return get_session().client("sts").get_caller_identity()["Account"]


def package_function() -> Path:
    """Package application code into a zip file."""
    print("  Packaging application code...")

    # Clean previous build
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True)

    if ZIP_PATH.exists():
        ZIP_PATH.unlink()

    # Copy application code into build dir
    code_map = {
        # api-server files (at root level in Lambda)
        "app/api-server/main.py": "main.py",
        "app/api-server/db.py": "db.py",
        "app/api-server/routes": "routes",
        # pipeline module
        "pipeline": "pipeline",
        # handler
        "lambda/api_handler.py": "api_handler.py",
        # deploy config (for aurora connection fallback)
        "deploy/aurora_config.json": "deploy/aurora_config.json",
    }

    for src_rel, dst_rel in code_map.items():
        src = PROJECT_ROOT / src_rel
        dst = BUILD_DIR / dst_rel

        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns(
                "__pycache__", "*.pyc", ".pytest_cache",
            ))
        elif src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    # Remove __pycache__ dirs that snuck in
    for cache_dir in BUILD_DIR.rglob("__pycache__"):
        shutil.rmtree(cache_dir)

    # Create zip
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in BUILD_DIR.rglob("*"):
            if file_path.is_file():
                arcname = str(file_path.relative_to(BUILD_DIR))
                zf.write(file_path, arcname)

    size_mb = ZIP_PATH.stat().st_size / (1024 * 1024)
    print(f"  Function package: {ZIP_PATH.name} ({size_mb:.1f} MB)")
    return ZIP_PATH


def package_layer() -> Path:
    """Package dependencies into a Lambda Layer zip.

    Pure-Python deps are installed locally. psycopg2-binary for Linux
    is fetched separately via pip download.
    """
    print("  Packaging dependencies layer...")

    layer_build = BUILD_DIR / "layer"
    layer_python = layer_build / "python"

    if layer_build.exists():
        shutil.rmtree(layer_build)
    layer_python.mkdir(parents=True)

    if LAYER_ZIP_PATH.exists():
        LAYER_ZIP_PATH.unlink()

    # Download ALL deps as Linux wheels via pip
    # This ensures compiled extensions (pydantic-core, psycopg2) are for Linux
    all_deps = ["mangum", "fastapi", "pydantic", "starlette", "psycopg2-binary"]
    wheel_dir = BUILD_DIR / "wheels"
    wheel_dir.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        [
            "pip", "download",
            *all_deps,
            "--platform", "manylinux2014_x86_64",
            "--implementation", "cp",
            "--python-version", "3.12",
            "--only-binary=:all:",
            "--dest", str(wheel_dir),
            "--quiet",
        ],
        check=True,
    )

    # Extract all wheels into the layer python dir
    for whl in wheel_dir.glob("*.whl"):
        with zipfile.ZipFile(whl, "r") as zf:
            zf.extractall(layer_python)

    # boto3 is already available in Lambda runtime — skip it

    # Remove unnecessary files to reduce size
    for pattern in ["*.dist-info", "__pycache__", "tests", "docs"]:
        for p in layer_python.rglob(pattern):
            if p.is_dir():
                shutil.rmtree(p)

    # Create zip
    with zipfile.ZipFile(LAYER_ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in layer_build.rglob("*"):
            if file_path.is_file():
                arcname = str(file_path.relative_to(layer_build))
                zf.write(file_path, arcname)

    size_mb = LAYER_ZIP_PATH.stat().st_size / (1024 * 1024)
    print(f"  Layer package: {LAYER_ZIP_PATH.name} ({size_mb:.1f} MB)")
    return LAYER_ZIP_PATH


def publish_layer(lambda_client) -> str:
    """Publish Lambda Layer. Returns layer version ARN."""
    print("  Publishing Lambda Layer...")

    with open(LAYER_ZIP_PATH, "rb") as f:
        layer_bytes = f.read()

    resp = lambda_client.publish_layer_version(
        LayerName=LAYER_NAME,
        Content={"ZipFile": layer_bytes},
        CompatibleRuntimes=[RUNTIME],
        Description="Dependencies for inv-mgmt-api (FastAPI, Mangum, psycopg2, boto3)",
    )
    layer_arn = resp["LayerVersionArn"]
    print(f"  Published layer: {layer_arn}")
    return layer_arn


def create_lambda_role(iam_client) -> str:
    """Create IAM role for Lambda with required permissions."""
    trust_policy = {
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "lambda.amazonaws.com"},
            "Action": "sts:AssumeRole",
        }],
    }

    try:
        resp = iam_client.get_role(RoleName=ROLE_NAME)
        role_arn = resp["Role"]["Arn"]
        print(f"  IAM role exists: {role_arn}")
        return role_arn
    except ClientError:
        pass

    resp = iam_client.create_role(
        RoleName=ROLE_NAME,
        AssumeRolePolicyDocument=json.dumps(trust_policy),
        Description="Lambda execution role for inv-mgmt API",
    )
    role_arn = resp["Role"]["Arn"]
    print(f"  Created IAM role: {role_arn}")

    # Attach managed policies
    policies = [
        "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
    ]
    for policy_arn in policies:
        iam_client.attach_role_policy(RoleName=ROLE_NAME, PolicyArn=policy_arn)

    # Read model IDs from pipeline config (single source of truth)
    pipeline_config = json.loads((PROJECT_ROOT / "pipeline" / "pipeline_config.json").read_text())
    models = pipeline_config.get("models", {})
    embedding_model = models.get("embedding_model_id", "amazon.titan-embed-text-v2:0")
    llm_model = models.get("llm_model_id", "us.anthropic.claude-sonnet-4-6-20260515-v1:0")

    # Inline policy for Amazon Bedrock + AWS Secrets Manager + VPC networking
    inline_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
                "Resource": [
                    f"arn:aws:bedrock:{REGION}::foundation-model/{embedding_model}",
                    f"arn:aws:bedrock:{REGION}::foundation-model/{llm_model}",
                ],
            },
            {
                "Effect": "Allow",
                "Action": ["secretsmanager:GetSecretValue"],
                "Resource": f"arn:aws:secretsmanager:{REGION}:*:secret:inv-mgmt-*",
            },
            {
                "Effect": "Allow",
                "Action": ["s3:PutObject", "s3:GetObject"],
                "Resource": f"arn:aws:s3:::inv-mgmt-inbox-*/*",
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
    iam_client.put_role_policy(
        RoleName=ROLE_NAME,
        PolicyName="inv-mgmt-api-permissions",
        PolicyDocument=json.dumps(inline_policy),
    )

    # Wait for role to propagate
    print("  Waiting for IAM role propagation...")
    time.sleep(10)
    return role_arn


def get_vpc_config() -> dict:
    """Get VPC config from Aurora to attach Lambda to the same network."""
    aurora_config = json.loads(AURORA_CONFIG_PATH.read_text())
    region = aurora_config.get("region", REGION)

    session = get_session()
    rds = session.client("rds", region_name=region)
    ec2 = session.client("ec2", region_name=region)

    cluster = rds.describe_db_clusters(DBClusterIdentifier="inv-mgmt-cluster")["DBClusters"][0]
    aurora_sg = [sg["VpcSecurityGroupId"] for sg in cluster.get("VpcSecurityGroups", [])]

    # Get subnets from Aurora's subnet group
    subnet_group = rds.describe_db_subnet_groups(
        DBSubnetGroupName=cluster["DBSubnetGroup"]
    )["DBSubnetGroups"][0]
    subnet_ids = [s["SubnetIdentifier"] for s in subnet_group["Subnets"]]

    # Create or find a Lambda SG in the same VPC
    vpc_id = subnet_group["VpcId"]
    sg_name = "inv-mgmt-api-lambda-sg"
    try:
        resp = ec2.describe_security_groups(
            Filters=[
                {"Name": "group-name", "Values": [sg_name]},
                {"Name": "vpc-id", "Values": [vpc_id]},
            ]
        )
        if resp["SecurityGroups"]:
            lambda_sg = resp["SecurityGroups"][0]["GroupId"]
        else:
            resp = ec2.create_security_group(
                GroupName=sg_name,
                Description="SG for inv-mgmt API Lambda (VPC-attached)",
                VpcId=vpc_id,
            )
            lambda_sg = resp["GroupId"]
            print(f"  Created Lambda SG: {lambda_sg}")
    except ClientError:
        resp = ec2.create_security_group(
            GroupName=sg_name,
            Description="SG for inv-mgmt API Lambda (VPC-attached)",
            VpcId=vpc_id,
        )
        lambda_sg = resp["GroupId"]
        print(f"  Created Lambda SG: {lambda_sg}")

    # Ensure Aurora SG allows inbound from Lambda SG on port 5432
    for sg_id in aurora_sg:
        try:
            ec2.authorize_security_group_ingress(
                GroupId=sg_id,
                IpPermissions=[{
                    "IpProtocol": "tcp",
                    "FromPort": 5432,
                    "ToPort": 5432,
                    "UserIdGroupPairs": [{"GroupId": lambda_sg, "Description": "API Lambda access"}],
                }],
            )
            print(f"  Authorized Lambda SG -> Aurora SG ({sg_id}) on port 5432")
        except ClientError as e:
            if "InvalidPermission.Duplicate" in str(e):
                pass
            else:
                print(f"  WARNING: Could not add SG rule: {e}")

    # Add API Lambda SG to existing VPC Interface endpoints (AWS Secrets Manager, Amazon Bedrock)
    interface_services = [
        f"com.amazonaws.{region}.secretsmanager",
        f"com.amazonaws.{region}.bedrock-runtime",
    ]
    for svc in interface_services:
        endpoints = ec2.describe_vpc_endpoints(Filters=[
            {"Name": "vpc-id", "Values": [vpc_id]},
            {"Name": "service-name", "Values": [svc]},
        ])
        for ep in endpoints.get("VpcEndpoints", []):
            existing_sgs = [g["GroupId"] for g in ep.get("Groups", [])]
            if lambda_sg not in existing_sgs:
                ec2.modify_vpc_endpoint(
                    VpcEndpointId=ep["VpcEndpointId"],
                    AddSecurityGroupIds=[lambda_sg],
                )
                svc_short = svc.split(".")[-1]
                print(f"  Added API Lambda SG to {svc_short} VPC endpoint")

    # Allow HTTPS inbound on VPC endpoint SGs from API Lambda SG
    endpoint_sgs = set()
    for svc in interface_services:
        endpoints = ec2.describe_vpc_endpoints(Filters=[
            {"Name": "vpc-id", "Values": [vpc_id]},
            {"Name": "service-name", "Values": [svc]},
        ])
        for ep in endpoints.get("VpcEndpoints", []):
            for g in ep.get("Groups", []):
                endpoint_sgs.add(g["GroupId"])
    for ep_sg in endpoint_sgs:
        try:
            ec2.authorize_security_group_ingress(
                GroupId=ep_sg,
                IpPermissions=[{
                    "IpProtocol": "tcp",
                    "FromPort": 443,
                    "ToPort": 443,
                    "UserIdGroupPairs": [{"GroupId": lambda_sg}],
                }],
            )
        except ClientError as e:
            if "InvalidPermission.Duplicate" not in str(e):
                raise

    return {
        "SubnetIds": subnet_ids,
        "SecurityGroupIds": [lambda_sg],
    }


def create_lambda_function(lambda_client, role_arn: str, layer_arn: str) -> str:
    """Create or update Lambda function. Returns function ARN."""
    aurora_config = json.loads(AURORA_CONFIG_PATH.read_text())

    pipeline_config = json.loads((PROJECT_ROOT / "pipeline" / "pipeline_config.json").read_text())
    models = pipeline_config.get("models", {})
    thresholds = pipeline_config.get("thresholds", {})

    env_vars = {
        "AURORA_SECRET_ARN": aurora_config["secret_arn"],
        "AURORA_CLUSTER_ENDPOINT": aurora_config["cluster_endpoint"],
        "AURORA_PORT": str(aurora_config["port"]),
        "AURORA_DATABASE": aurora_config["database"],
        "AWS_REGION_NAME": aurora_config["region"],
        "EMBEDDING_MODEL_ID": models.get("embedding_model_id", "amazon.titan-embed-text-v2:0"),
        "LLM_MODEL_ID": models.get("llm_model_id", "us.anthropic.claude-sonnet-4-6-20260515-v1:0"),
        "PASS1_THRESHOLD": str(thresholds.get("pass1_cosine", 0.50)),
        "PASS2_THRESHOLD": str(thresholds.get("pass2_ai_score", 0.85)),
    }

    # Add S3 inbox config if deployed
    s3_inbox_config_path = PROJECT_ROOT / "deploy" / "s3_inbox_config.json"
    if s3_inbox_config_path.exists():
        s3c = json.loads(s3_inbox_config_path.read_text())
        env_vars["INGEST_BUCKET"] = s3c["bucket_name"]
        env_vars["S3_INPUT_PREFIX"] = s3c.get("input_prefix", "input/")
        env_vars["S3_PROCESSED_PREFIX"] = s3c.get("processed_prefix", "processed/")

    # Add CORS origins: localhost for dev + CloudFront if deployed
    cors_origins = ["http://localhost:3000"]
    frontend_config_path = PROJECT_ROOT / "deploy" / "frontend_config.json"
    if frontend_config_path.exists():
        fc = json.loads(frontend_config_path.read_text())
        if fc.get("url"):
            cors_origins.append(fc["url"])
    env_vars["CORS_ORIGIN"] = ",".join(cors_origins)

    # Get VPC config so Lambda can reach Aurora
    print("  Configuring VPC attachment (same VPC as Aurora)...")
    vpc_config = get_vpc_config()

    with open(ZIP_PATH, "rb") as f:
        zip_bytes = f.read()

    try:
        resp = lambda_client.get_function(FunctionName=FUNCTION_NAME)
        # Update existing function
        print("  Updating Lambda function code...")
        lambda_client.update_function_code(
            FunctionName=FUNCTION_NAME,
            ZipFile=zip_bytes,
        )
        # Wait for update to complete
        waiter = lambda_client.get_waiter("function_updated_v2")
        waiter.wait(FunctionName=FUNCTION_NAME)

        lambda_client.update_function_configuration(
            FunctionName=FUNCTION_NAME,
            MemorySize=MEMORY_MB,
            Timeout=TIMEOUT_SECONDS,
            Environment={"Variables": env_vars},
            Layers=[layer_arn],
            VpcConfig=vpc_config,
        )
        waiter.wait(FunctionName=FUNCTION_NAME)
        function_arn = resp["Configuration"]["FunctionArn"]
        print(f"  Updated Lambda: {function_arn}")
        return function_arn
    except ClientError:
        pass

    print("  Creating Lambda function...")
    resp = lambda_client.create_function(
        FunctionName=FUNCTION_NAME,
        Runtime=RUNTIME,
        Role=role_arn,
        Handler="api_handler.handler",
        Code={"ZipFile": zip_bytes},
        MemorySize=MEMORY_MB,
        Timeout=TIMEOUT_SECONDS,
        Environment={"Variables": env_vars},
        Layers=[layer_arn],
        Architectures=["x86_64"],
        VpcConfig=vpc_config,
    )
    function_arn = resp["FunctionArn"]

    # Wait until active
    print("  Waiting for Lambda to become active...")
    waiter = lambda_client.get_waiter("function_active_v2")
    waiter.wait(FunctionName=FUNCTION_NAME)

    print(f"  Created Lambda: {function_arn}")
    return function_arn


def create_api_gateway(apigw_client, function_arn: str) -> str:
    """Create HTTP API Gateway with Lambda integration. Returns API URL."""
    account_id = get_account_id()

    # Check if API already exists
    apis = apigw_client.get_apis()["Items"]
    existing = [a for a in apis if a["Name"] == API_NAME]

    if existing:
        api_id = existing[0]["ApiId"]
        api_url = existing[0]["ApiEndpoint"]
        print(f"  API Gateway exists: {api_url}")
        # Ensure Lambda invoke permission exists (may have been lost on function recreate)
        lambda_client = get_session().client("lambda", region_name=REGION)
        try:
            lambda_client.add_permission(
                FunctionName=FUNCTION_NAME,
                StatementId="apigateway-invoke",
                Action="lambda:InvokeFunction",
                Principal="apigateway.amazonaws.com",
                SourceArn=f"arn:aws:execute-api:{REGION}:{account_id}:{api_id}/*",
            )
            print("  Re-added API Gateway invoke permission")
        except ClientError as e:
            if "ResourceConflictException" not in str(e):
                raise
        return api_url

    # Create HTTP API with Lambda proxy
    print("  Creating API Gateway HTTP API...")
    resp = apigw_client.create_api(
        Name=API_NAME,
        ProtocolType="HTTP",
        Target=function_arn,
        CorsConfiguration={
            "AllowOrigins": ["*"],
            "AllowMethods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            "AllowHeaders": ["*"],
            "MaxAge": 86400,
        },
    )
    api_id = resp["ApiId"]
    api_url = resp["ApiEndpoint"]

    # Grant API Gateway permission to invoke Lambda
    lambda_client = get_session().client("lambda", region_name=REGION)
    try:
        lambda_client.add_permission(
            FunctionName=FUNCTION_NAME,
            StatementId="apigateway-invoke",
            Action="lambda:InvokeFunction",
            Principal="apigateway.amazonaws.com",
            SourceArn=f"arn:aws:execute-api:{REGION}:{account_id}:{api_id}/*",
        )
    except ClientError:
        pass

    print(f"  Created API Gateway: {api_url}")
    return api_url


def deploy():
    """Full deployment: package → layer → Lambda → API Gateway."""
    print("\n=== Deploying Invoice Review API to Lambda ===\n")

    if not AURORA_CONFIG_PATH.exists():
        print("ERROR: deploy/aurora_config.json not found. Run deploy_aurora.py first.")
        sys.exit(1)

    session = get_session()
    iam_client = session.client("iam", region_name=REGION)
    lambda_client = session.client("lambda", region_name=REGION)
    apigw_client = session.client("apigatewayv2", region_name=REGION)

    # Step 1: Package code
    print("[1/5] Packaging application code...")
    package_function()

    # Step 2: Package layer
    print("[2/5] Packaging dependencies layer...")
    package_layer()

    # Step 3: Publish layer
    print("[3/5] Publishing Lambda Layer...")
    layer_arn = publish_layer(lambda_client)

    # Step 4: IAM + Lambda
    print("[4/5] Deploying Lambda function...")
    role_arn = create_lambda_role(iam_client)
    function_arn = create_lambda_function(lambda_client, role_arn, layer_arn)

    # Step 5: API Gateway
    print("[5/5] Setting up API Gateway...")
    api_url = create_api_gateway(apigw_client, function_arn)

    # Save config
    config = {
        "function_name": FUNCTION_NAME,
        "function_arn": function_arn,
        "api_url": api_url,
        "layer_arn": layer_arn,
        "role_arn": role_arn,
        "region": REGION,
    }
    CONFIG_PATH.write_text(json.dumps(config, indent=2))
    save_output("lambda_api", config)

    # Clean up build artifacts
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)

    print(f"\n{'='*50}")
    print(f"  API deployed successfully!")
    print(f"  URL: {api_url}")
    print(f"  Health check: {api_url}/api/health")
    print(f"  Config saved to: {CONFIG_PATH}")
    print(f"{'='*50}\n")

    return api_url


def teardown():
    """Remove all Lambda API resources."""
    print("\n=== Tearing down Lambda API ===\n")

    session = get_session()
    lambda_client = session.client("lambda", region_name=REGION)
    apigw_client = session.client("apigatewayv2", region_name=REGION)
    iam_client = session.client("iam", region_name=REGION)

    # Delete API Gateway
    apis = apigw_client.get_apis()["Items"]
    for api in apis:
        if api["Name"] == API_NAME:
            apigw_client.delete_api(ApiId=api["ApiId"])
            print(f"  Deleted API Gateway: {api['ApiId']}")

    # Delete Lambda
    try:
        lambda_client.delete_function(FunctionName=FUNCTION_NAME)
        print(f"  Deleted Lambda: {FUNCTION_NAME}")
    except ClientError:
        pass

    # Delete Lambda Layer (all versions)
    try:
        versions = lambda_client.list_layer_versions(LayerName=LAYER_NAME)
        for v in versions["LayerVersions"]:
            lambda_client.delete_layer_version(
                LayerName=LAYER_NAME, VersionNumber=v["Version"]
            )
        print(f"  Deleted Lambda Layer: {LAYER_NAME}")
    except ClientError:
        pass

    # Delete IAM role
    try:
        attached = iam_client.list_attached_role_policies(RoleName=ROLE_NAME)
        for p in attached["AttachedPolicies"]:
            iam_client.detach_role_policy(RoleName=ROLE_NAME, PolicyArn=p["PolicyArn"])
        inline = iam_client.list_role_policies(RoleName=ROLE_NAME)
        for name in inline["PolicyNames"]:
            iam_client.delete_role_policy(RoleName=ROLE_NAME, PolicyName=name)
        iam_client.delete_role(RoleName=ROLE_NAME)
        print(f"  Deleted IAM role: {ROLE_NAME}")
    except ClientError:
        pass

    # Remove config and build artifacts
    for path in [CONFIG_PATH, ZIP_PATH, LAYER_ZIP_PATH]:
        if path.exists():
            path.unlink()
            print(f"  Removed {path.name}")
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)

    print("\n  Teardown complete.\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Deploy FastAPI to Lambda + API Gateway")
    parser.add_argument("--teardown", action="store_true", help="Remove all resources")
    args = parser.parse_args()

    if args.teardown:
        teardown()
    else:
        deploy()
