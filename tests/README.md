<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Tests (Work in Progress)

> This module is planned but not yet implemented. The structure below outlines the intended test approach.

## Test Categories

| Type | Framework | What It Tests |
|------|-----------|---------------|
| Unit | pytest | Data loader functions, detection rule logic |
| Agent E2E | Custom runner | Tool selection accuracy, response quality |
| API Integration | pytest + requests | Express API endpoints with synthetic data |

## Running Tests

```bash
# Unit tests
uv run python -m pytest tests/ -v

# Agent E2E (when implemented)
uv run python tests/test_agent_e2e.py
```
