# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Generate AWS architecture diagrams using the `diagrams` library.

Prerequisites:
  pip install diagrams
  Install Graphviz: https://graphviz.org/download/
  (Windows installer — check "Add to system PATH")

Usage:
  python scripts/generate_architecture_diagram.py

Output:
  docs/images/iris_deployed_architecture.png
  docs/images/iris_local_architecture.png
"""

import os

from diagrams import Cluster, Diagram, Edge
from diagrams.aws.compute import Lambda
from diagrams.aws.database import Aurora
from diagrams.aws.integration import Eventbridge
from diagrams.aws.ml import Bedrock
from diagrams.aws.network import CloudFront, APIGateway
from diagrams.aws.security import SecretsManager
from diagrams.aws.storage import S3
from diagrams.onprem.client import User
from diagrams.programming.framework import React, FastAPI
from diagrams.programming.language import Python

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "docs", "images")
os.makedirs(OUTPUT_DIR, exist_ok=True)

GRAPH_DEFAULTS = {
    "dpi": "150",
    "pad": "0.8",
    "nodesep": "1.0",
    "ranksep": "1.2",
}
NODE_DEFAULTS = {"fontsize": "11"}


def deployed_architecture():
    """Generate the deployed (Lambda + CloudFront) architecture diagram."""
    filepath = os.path.join(OUTPUT_DIR, "iris_deployed_architecture")

    with Diagram(
        "IRIS — Deployed Architecture",
        filename=filepath,
        show=False,
        direction="LR",
        graph_attr=GRAPH_DEFAULTS,
        node_attr=NODE_DEFAULTS,
    ):
        user = User("Browser")

        with Cluster("AWS Cloud (us-west-2)"):
            cdn = CloudFront("CloudFront CDN")
            apigw = APIGateway("API Gateway")

            with Cluster("Compute"):
                api_lambda = Lambda("API Lambda")
                ingest_lambda = Lambda("Ingest Lambda")

            with Cluster("Storage & Data"):
                s3 = S3("S3 Inbox")
                aurora = Aurora("Aurora PostgreSQL")
                secrets = SecretsManager("Secrets Manager")

            with Cluster("AI / ML"):
                bedrock = Bedrock("Amazon Bedrock")

            eb = Eventbridge("EventBridge")

        user >> Edge(label="HTTPS") >> cdn
        cdn >> Edge(label="API requests") >> apigw
        cdn >> Edge(label="presigned upload", style="dashed") >> s3

        apigw >> api_lambda
        api_lambda >> Edge(label="read results") >> aurora
        api_lambda >> Edge(label="generate email") >> bedrock
        api_lambda >> secrets

        s3 >> Edge(label="event") >> eb
        eb >> Edge(label="trigger") >> ingest_lambda
        ingest_lambda >> Edge(label="embed + filter + judge") >> aurora
        ingest_lambda >> Edge(label="Titan + Claude") >> bedrock

    print(f"  Generated: {filepath}.png")




def poc_runtime_placement():
    """PoC runtime — matches 'Runtime Component Placement' Mermaid in ARCHITECTURE-1.md."""
    filepath = os.path.join(OUTPUT_DIR, "iris_poc_runtime")

    with Diagram(
        "IRIS — Runtime Component Placement (PoC)",
        filename=filepath,
        show=False,
        direction="LR",
        graph_attr={**GRAPH_DEFAULTS, "ranksep": "1.5"},
        node_attr=NODE_DEFAULTS,
    ):
        with Cluster("Developer Laptop (localhost)"):
            ui = React("React UI\n(Vite :3000)")
            api = FastAPI("FastAPI Server\n(uvicorn :8000)")
            cli = Python("Pipeline CLI\n(Batch orchestrator)")

        with Cluster("AWS Cloud (us-west-2)"):
            with Cluster("Amazon Bedrock"):
                titan = Bedrock("Titan Embeddings v2")
                claude = Bedrock("Claude Sonnet")

            with Cluster("Aurora Serverless v2\n(PostgreSQL 16)"):
                aurora = Aurora("pgvector\n+ Invoice data")

            secrets = SecretsManager("Secrets Manager")

        ui >> Edge(label="HTTP\nlocalhost:8000") >> api
        api >> Edge(label="psycopg2\nTCP 5432 (public)") >> aurora
        api >> Edge(label="boto3 HTTPS\nConverse API") >> claude
        api >> Edge(label="boto3 HTTPS") >> secrets
        cli >> Edge(label="psycopg2\nTCP 5432") >> aurora
        cli >> Edge(label="boto3 HTTPS") >> titan
        cli >> Edge(label="boto3 HTTPS\nConverse API") >> claude

    print(f"  Generated: {filepath}.png")


def production_target():
    """Production target — matches 'Production Architecture (Target)' Mermaid."""
    filepath = os.path.join(OUTPUT_DIR, "iris_production_target")

    from diagrams.aws.security import Cognito
    from diagrams.aws.network import Endpoint, VPC as VPCIcon
    from diagrams.aws.integration import StepFunctions

    with Diagram(
        "IRIS — Production Architecture (Target)",
        filename=filepath,
        show=False,
        direction="TB",
        graph_attr={**GRAPH_DEFAULTS, "ranksep": "1.0", "nodesep": "0.8"},
        node_attr=NODE_DEFAULTS,
    ):
        user = User("Browser")

        with Cluster("CloudFront CDN"):
            cdn = CloudFront("Static Assets\n(S3 origin)")

        with Cluster("API Gateway (HTTP API)"):
            cognito = Cognito("Cognito JWT\nAuthorizer")
            apigw = APIGateway("Routes")

        with Cluster("Ingestion Pipeline"):
            s3_inbox = S3("S3 Bucket\n(invoice upload)")
            eb = Eventbridge("EventBridge")
            step_fn = StepFunctions("Step Functions")
            ingest_lambda = Lambda("Ingest Lambda\n(extract > embed > store)")

        with Cluster("VPC (Private Subnets)"):
            api_lambda = Lambda("API Lambda\n(FastAPI + Mangum)\n1024MB, 60s timeout")

            with Cluster("Security Group (shared)"):
                aurora = Aurora("Aurora Serverless v2\n(PostgreSQL 16 + pgvector)\nNo public endpoint")

            with Cluster("VPC Interface Endpoints\n(private DNS)"):
                br_endpoint = Endpoint("bedrock-runtime")
                sm_endpoint = Endpoint("secretsmanager")

        with Cluster("Amazon Bedrock"):
            titan = Bedrock("Titan Embeddings v2")
            claude = Bedrock("Claude Sonnet")

        # User flows
        user >> Edge(label="HTTPS") >> cdn
        user >> Edge(label="HTTPS") >> cognito
        cognito >> apigw >> api_lambda

        # API Lambda connections (VPC internal)
        api_lambda >> Edge(label="port 5432\n(same SG)") >> aurora
        api_lambda >> Edge(label="HTTPS via\nVPC endpoint") >> br_endpoint
        api_lambda >> Edge(label="HTTPS via\nVPC endpoint") >> sm_endpoint
        br_endpoint >> Edge(label="AWS backbone\n(no internet)") >> claude

        # Ingest pipeline
        s3_inbox >> Edge(label="ObjectCreated") >> eb
        eb >> step_fn >> ingest_lambda
        ingest_lambda >> aurora
        ingest_lambda >> titan

    print(f"  Generated: {filepath}.png")


if __name__ == "__main__":
    print("Generating architecture diagrams...")
    print()
    deployed_architecture()
    poc_runtime_placement()
    production_target()
    print()
    print(f"Output directory: {os.path.abspath(OUTPUT_DIR)}")
