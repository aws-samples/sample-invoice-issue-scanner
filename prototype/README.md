<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Prototype — IRIS (Invoice Review & Issue Scanner)

> **Status: Frozen.** This is the offline demo UI (static JSON data, no AWS required).
> Active development happens in [`app/`](../app/README.md) which connects to live Amazon Aurora + Amazon Bedrock.

React + Express prototype demonstrating the invoice review workflow with static data.

## Prerequisites

From the **project root**, run `mise install` to get the right Python, Node, and uv versions (see [root README](../README.md#prerequisites) for mise setup). If you don't have mise, manually install Python 3.12+, Node 22+, and [uv](https://docs.astral.sh/uv/).

## Structure

```
prototype/
├── ui/              # React 18 + Vite + Tailwind frontend
├── api-server/      # Express + TypeScript backend
├── data/            # Synthetic JSON invoice datasets
├── start_servers.py # Cross-platform launcher (ports 3000 + 8000)
└── kill_ports.py    # Port cleanup utility
```

## Setup

```bash
# Install dependencies (from prototype/)
cd ui && npm install
cd ../api-server && npm install
```

## Running

```bash
# Start both servers (from prototype/)
python start_servers.py

# Or start individually:
cd ui && npm run dev          # Frontend on :3000
cd api-server && npm run dev  # Backend on :8000
```

## Pages

| Page | Route | CUJ | Description |
|------|-------|-----|-------------|
| Dashboard | `/dashboard` | CUJ 1 | Summary cards + error report table |
| Invoice Detail | `/invoice/:id` | CUJ 2A | Single invoice with keyword highlighting |
| Side-by-Side | `/compare/:id1/:id2` | CUJ 2B | Duplicate pair comparison |
| AI Similarity | `/ai-similarity/:id1/:id2` | CUJ 3 | AI analysis with score + explanation |
| Pipeline Admin | `/admin` | CUJ 4 | Pipeline health + run history |
| Review Queue | `/admin/review` | CUJ 4 | Manual review queue for failures |
| Exception Detail | `/admin/review/:id` | CUJ 4 | Edit + re-submit failed invoices |
| Historical Search | `/search` | CUJ 5 | Search 90-day invoice archive |

## Data

All synthetic data lives in `data/` as JSON files, derived from synthetic invoice scenarios. The Express API serves these files directly.
