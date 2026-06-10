# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""AgentCore HTTP entrypoint (stub)."""

# This module will serve as the HTTP wrapper for deploying the agent
# to Amazon Bedrock AgentCore Runtime as an ARM64 container.
# For now it's a placeholder that imports the agent creation logic.

from agent.main import create_agent


def handler(event: dict) -> dict:
    """Handle an incoming AgentCore request."""
    agent = create_agent()
    query = event.get("query", "")
    if not query:
        return {"status": "error", "message": "No query provided"}
    response = agent(query)
    return {"status": "ok", "response": str(response)}
