# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Database connection pool for the FastAPI server.
"""

import json
import threading
from contextlib import contextmanager

import boto3
import psycopg2
from psycopg2.pool import SimpleConnectionPool

from pipeline.config import get_boto3_session, load_aurora_config

_pool: SimpleConnectionPool = None
_pool_lock = threading.Lock()


def init_pool(min_conn: int = 2, max_conn: int = 10):
    """Initialize the connection pool."""
    global _pool
    config = load_aurora_config()
    sm_client = get_boto3_session().client("secretsmanager", region_name=config["region"])
    secret = json.loads(
        sm_client.get_secret_value(SecretId=config["secret_arn"])["SecretString"]
    )

    _pool = SimpleConnectionPool(
        min_conn,
        max_conn,
        host=config["cluster_endpoint"],
        port=config["port"],
        dbname=config["database"],
        user=secret["username"],
        password=secret["password"],
        sslmode="require",
        connect_timeout=10,
    )


@contextmanager
def get_conn():
    """Get a connection from the pool."""
    with _pool_lock:
        if _pool is None:
            init_pool()
        conn = _pool.getconn()
    try:
        yield conn
    finally:
        with _pool_lock:
            _pool.putconn(conn)
