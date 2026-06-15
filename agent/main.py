# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Invoice Review Agent — CLI entry point (interactive + single-query modes)."""

import argparse
import sys

from strands import Agent
from strands.models.bedrock import BedrockModel

from agent.system_prompt import SYSTEM_PROMPT
from agent.tools import ALL_TOOLS
from pipeline.config import LLM_MODEL_ID, AWS_REGION


def create_agent() -> Agent:
    model = BedrockModel(
        model_id=LLM_MODEL_ID,
        region_name=AWS_REGION,
    )
    return Agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=ALL_TOOLS,
    )


def interactive_mode(agent: Agent):
    print("Invoice Review Agent — Interactive Mode")
    print("Type 'quit' or 'exit' to leave.\n")
    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break
        if user_input.lower() in ("quit", "exit", "q"):
            print("Goodbye.")
            break
        if not user_input:
            continue
        response = agent(user_input)
        print(f"\nAgent: {response}\n")


def main():
    parser = argparse.ArgumentParser(description="Invoice Review Agent")
    parser.add_argument("--query", "-q", type=str, help="Single query mode")
    args = parser.parse_args()

    agent = create_agent()

    if args.query:
        response = agent(args.query)
        print(response)
    else:
        interactive_mode(agent)


if __name__ == "__main__":
    main()
