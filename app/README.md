<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# App — Live Application (UI + API)

The production-ready application with a React frontend and FastAPI backend, connected to Amazon Aurora and Amazon Bedrock.

## Structure

```
app/
├── ui/                  # React + Vite + Tailwind frontend
│   ├── src/pages/       # Dashboard, AISimilarity, ExceptionDetail, etc.
│   ├── src/api/         # Axios client + TanStack Query hooks
│   ├── src/hooks/       # useAuth, useTheme
│   └── public/invoices/ # Sample PDF invoices for exception detail views
├── api-server/          # FastAPI backend
│   ├── main.py          # App entry, CORS, route registration
│   ├── db.py            # Aurora connection pool (Secrets Manager)
│   └── routes/          # similarity.py, invoices.py
├── start_servers.py     # Cross-platform launcher (starts both UI + API)
└── kill_ports.py        # Utility to free ports 3000/8000
```

## Running locally

```bash
python app/start_servers.py
```

This starts:
- **UI** on http://localhost:3000 (Vite dev server with hot reload)
- **API** on http://localhost:8000 (uvicorn with auto-reload)

Requires Aurora to be deployed and `deploy/aurora_config.json` to exist. See [QUICKSTART.md](../docs/engineering/QUICKSTART.md) Path B.

## API endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | Health check (returns invoice count from Aurora) |
| GET | `/api/invoices` | List all invoices |
| GET | `/api/ai-similarity/candidates` | Dashboard feed — all pairs with Pass 2 results |
| GET | `/api/ai-similarity/{id1}/{id2}` | Full analysis for a specific pair (cached or live) |
| POST | `/api/ai-similarity/generate-clarification` | Generate vendor clarification email via Claude |

## Difference from `prototype/`

| | `app/` (this folder) | `prototype/` |
|---|---|---|
| Data source | Live Amazon Aurora + Amazon Bedrock | Static JSON files |
| AI analysis | Real Claude calls | Mock/static responses |
| Requires AWS | Yes | No |
| Use case | Development, demos with live data | Offline demos, no cloud needed |
