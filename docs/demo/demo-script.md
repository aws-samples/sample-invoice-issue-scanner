<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Demo Script — Invoice Review System

## Setup (Before Demo)

1. Start servers: `python prototype/start_servers.py`
2. Open browser to http://localhost:3000
3. Verify dashboard loads with 8 flagged invoices

## Act 1: The Morning Routine (CUJ 1 — Dashboard)

**Talk Track:** "Every morning, the invoice approver opens this dashboard and sees exactly which invoices need attention. Today there are 12 flagged — 4 keyword matches, 6 duplicate data matches, and 2 AI similarity matches."

- Show summary cards
- Filter by "Dup Work Order" to narrow the table
- Sort by Total (descending) to prioritize high-dollar items

## Act 2: Drilling Into a Duplicate (CUJ 2 — Side-by-Side)

**Talk Track:** "Let's look at these two Subtech HVAC invoices flagged for the same Work Order. Click the row and you see them side-by-side."

- Click INV-002 row → Side-by-Side Comparison
- Point out: match reason banner, highlighted Work Order #86341
- Show field comparison summary (date differs by 1 day, total differs by $100)

## Act 3: AI Catches What Rules Miss (CUJ 3 — AI Similarity)

**Talk Track:** "Now here's where it gets interesting. These two invoices don't share a Work Order or exact amount, but the AI flagged them at 92% similarity. Let's see why."

- Navigate back to dashboard
- Click the AI Similarity (92%) row → AI Similarity view
- Walk through: similarity score, overview, similarities found, key differences
- Highlight: "Same complaint, same fix, same materials — 4 days apart"

## Act 4: Nothing Falls Through the Cracks (CUJ 4 — Admin)

**Talk Track:** "On the admin side, we monitor preprocessing health. Today 8 of 142 invoices failed the quality gate — 3 are waiting for manual review."

- Navigate to Pipeline Admin
- Show run history trend
- Click into Manual Review Queue
- Open EXC-001: Unknown Vendor → show suggested vendor match

## Act 5: Historical Context (CUJ 5 — Search)

**Talk Track:** "When a 'Revised' invoice is flagged, the approver can instantly search for the original."

- Navigate to a Rule 3 flagged invoice
- Click "Search for Original Invoice"
- Show pre-populated search with context banner
- Find the original invoice by matching date and amount
