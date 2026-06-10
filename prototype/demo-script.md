<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Prototype Demo Script — Invoice Review System

A step-by-step walkthrough of the prototype. Each section maps to a Critical User Journey (CUJ), includes the exact clicks to perform, what you'll see on screen, and the talking points to hit.

**Duration:** ~20 minutes for full walkthrough (including optional Acts 9–10), ~10 minutes for highlights only (Acts 1, 3, 5, 5b).

**Prerequisites:** Start the prototype with `python start_servers.py` and open http://localhost:3000.

## The Five Detection Rules

| Rule | Name | What It Detects | Example |
|------|------|-----------------|---------|
| 1 | Keyword — "Issue" | Octank Equipment Rentals invoices containing "Issue" in the description, indicating the problem may be the customer's responsibility | Invoice describes "Issue found with customer-owned equipment" — AnyCompany shouldn't pay for repairs they caused |
| 2 | Duplicate Work Order | Invoices coded to **Field Ops Outsourced Labor** GL accounts where the same work order number appears on multiple pending or completed invoices | Two invoices both cite WO #86341 under Outsourced Labor GL codes — likely billed twice for the same job |
| 3 | Keyword — "Revised" | Any invoice containing "Revised" in the description, indicating a re-issued invoice | Invoice marked "Revised" may be a corrected version of an already-paid original — risk of paying both |
| 4 | Duplicate Date + Amount | Same vendor, same site, same invoice date, same dollar amount across two invoices | Two invoices from Vendor X at Site Y, both dated 03/15 for $2,450.00 — same work billed twice |
| 5 | AI Semantic Similarity | Invoices scoped to **Maintenance and HVAC Install** GL accounts from the same vendor and site describing semantically similar work, even when numbers, dates, and amounts differ | Two invoices describe "replaced compressor on rooftop unit #3" in different words — same job, different paperwork |

> Rules 1-4 are deterministic (keyword lookups and field matching). Rule 5 is the only rule requiring AI — embeddings + LLM analysis to catch duplicates that structured rules cannot see.

---

## Act 1: The Morning Routine (Dashboard)

**CUJ 1 | Route: `/dashboard` | Persona: Invoice Approver**

### Setup

Open the browser. You should land on the **Invoice Review Dashboard** automatically (the root `/` redirects to `/dashboard`).

### What You See

- **Header**: "Invoice Review Dashboard" with "Last run: Today 6:00 AM" in the top-right
- **Four summary cards** in a row:
  - **17** Total Flagged (red)
  - **5** Keyword Matches (amber)
  - **8** Duplicate Data Match (orange)
  - **4** AI Similar Matches (purple)
- **Two filter dropdowns**: Error Condition and Vendor
- **Error report table** with 13 rows showing flagged invoices — note the two status columns:
  - **AP Status** — the invoice's payment status from the AP/ERP system (PENDING, COMPLETE, PAID). Hover for tooltip. Has an info icon (ℹ️) in the header.
  - **Review Status** — the review status within this tool (NEW, IN REVIEW, RESOLVED). Hover for tooltip. Also has an info icon.
- **Footer**: "Showing 13 of 13 flagged invoices"

### Click Path

1. **Point at the summary cards.** These give the approver an at-a-glance triage every morning.
2. **Hover over a COMPLETE badge** in the AP Status column — the tooltip says "AP System: Invoice approved and processed — payment issued or scheduled." Then **hover over the AP Status column header** — the tooltip says "Payment status from the AP/ERP system — not this review tool."
3. **Point out the Review Status column** — most invoices show "NEW" (blue), while the two Dup Work Order invoices (#6130 and #6135) show "IN REVIEW" (amber), indicating an approver has started looking at them.
4. **Use the Error Condition dropdown** — select `Dup Work Order`. Table filters to show only the two Subtech HVAC invoices (#6130 and #6135) at site POOG-1001.
5. **Reset to "All"**, then **use the Vendor dropdown** — select `Octank Equipment Rentals`. Now you see only the one Rule 1 keyword hit.
6. **Reset to "All"** to show the full table again.

### Talking Points

> "Every morning, the invoice approver opens this dashboard and in one glance sees exactly how many invoices need their attention. Today there are 17 flagged across three detection engine types."

> "The system runs three engines in parallel: a keyword scanner for cost-responsibility and revised invoices, a structured data matcher for duplicate work orders and date-amount pairs, and an AI semantic analyzer for descriptions that are too similar. Each engine flags independently — the approver sees a unified report."

> "Notice the two status columns. **AP Status** is the payment status from the AP system — PENDING means not yet approved, COMPLETE means already approved and processed, PAID means the check has cleared. This is important: when a COMPLETE or PAID invoice shows up on this dashboard, it means the system caught a potential issue *after* money already went out the door. That's a recovery opportunity, not just prevention."

> "**Review Status** tracks where the approver is in their workflow within this tool — NEW means nobody's looked at it yet, IN REVIEW means someone is actively working it, RESOLVED means a decision was made. You can see the two duplicate work order invoices are already IN REVIEW."

> "Filters let them focus: just show me duplicate work orders, or just show me a specific vendor."

---

## Act 2: Customer-Responsible Damage (Invoice Detail — Rule 1)

**CUJ 2 Path A | Route: `/invoice/INV-001` | Persona: Invoice Approver**

### Click Path

1. From the Dashboard, **click the first row** — Octank Equipment Rentals, Invoice #253326865-001, $385.61, Error Condition: `Keyword: "Issue"`.

### What You See

- **Back to Dashboard** link at the top
- **Page title**: "Invoice Detail — Rule 1: Keyword Match ("ISSUE")"
- **Amber banner**: "Error Condition: Possible Customer Responsible Based on Description of Issue Found"
- **Invoice Header** card: Octank Equipment Rentals, GC-682, 09/22/2025, COMPLETED, $385.61, Customer Responsible: 1
- **Invoice Description** with the word **"ISSUE"** highlighted in yellow: `ISSUE: CUSTOMER DAMAGE AND CLEANING`
- The surrounding context is visible: CAUSE (machine broken, fill cap missing, grease), CORRECTION (replace crown, fill cap, GFI)
- **Action buttons**: "Mark Customer Responsible", "Dismiss Flag", "Add Note"

### Talking Points

> "Rule 1 is simple but high-value. Octank Equipment Rentals invoices that say 'Issue' in the description almost always mean customer-caused damage — that cost should go back to the customer, not to the facilities management company."

> "Notice the keyword is highlighted in context. The approver doesn't need to read the whole invoice — the system pinpoints exactly where the issue is. They can see the cause, the correction, and make a decision in seconds."

> "One click to mark it Customer Responsible. Done. Next invoice."

### Navigate Back

Click **"Back to Dashboard"** to return.

---

## Act 3: Duplicate Work Order Detection (Side-by-Side — Rule 2)

**CUJ 2 Path B | Route: `/compare/INV-002/INV-003` | Persona: Invoice Approver**

### Click Path

1. From the Dashboard, **click the second row** — Subtech HVAC, Invoice #6130, $3,921.00, Error Condition: `Dup Work Order #86341`.

### What You See

- **Page title**: "Side-by-Side Comparison — Rule 2: Duplicate Work Order"
- **Amber banner**: "Match Reason: Both invoices reference Work Order #86341"
- **Two invoice cards side by side**:
  - Left: Invoice 6130 — 03/03/2025, AP Status: PENDING, $3,921.00, WO# **86341** (highlighted yellow)
  - Right: Invoice 6135 — 03/04/2025, AP Status: COMPLETE (hover shows tooltip), $3,821.00, WO# **86341** (highlighted yellow)
  - Both descriptions are nearly identical (same materials, same labor)
- **Field Comparison Summary** table:
  - Vendor: YES (both Subtech HVAC)
  - Site: YES (both POOG-1001)
  - Work Order #: **YES (flagged)** — this is why it was caught
  - Date: **NO** (03/03 vs 03/04 — one day apart)
  - Total: **NO** ($3,921 vs $3,821 — $100 difference)
- **Action buttons**: Reject Invoice 6130, Reject Invoice 6135, Reject Both, Dismiss Flag, Add Note

### Talking Points

> "These two invoices are from the same vendor, at the same site, referencing the same Work Order #86341, one day apart, $100 difference in total. The descriptions are nearly identical — same materials, same labor."

> "The field comparison summary makes it obvious: vendor match, site match, work order match. The only differences are date and total. This is almost certainly a duplicate."

> "The structured data matcher caught this with zero AI cost — it's a simple field comparison. You don't need a language model to spot two invoices with the same work order number. We reserve AI for cases that actually need it."

> "The approver can reject one, both, or dismiss the flag — all with one click."

### Navigate Back

Click **"Back to Dashboard"** to return.

---

## Act 4: Duplicate Date + Amount (Side-by-Side — Rule 4)

**CUJ 2 Path B | Route: `/compare/INV-005/INV-006` | Persona: Invoice Approver**

### Click Path

1. From the Dashboard, **click the row** for Invoice #7455 at DENNYS-7802, Error Condition: `Dup Date + Amount`.

### What You See

- **Page title**: "Side-by-Side Comparison — Rule 4: Duplicate Date + Amount"
- **Amber banner**: "Match Reason: Both invoices share the same Invoice Date (08/05/2025) and Amount ($840.00)"
- Both invoices are from Subtech HVAC at DENNYS-7802, same date, same amount, same work order, same description
- **Field Comparison Summary**: Vendor YES, Site YES, Work Order YES, Date **YES**, Total **YES**

### Talking Points

> "Rule 4 catches a different pattern — same vendor, same site, same date, same dollar amount. Even if the invoice numbers are different, when two invoices land on the same day for the same amount, that's a red flag."

> "Notice how Rule 2 and Rule 4 are actually the same engine with different configuration. Rule 2 matches on work order number. Rule 4 matches on date plus amount. We built one configurable duplicate detector, not two separate systems."

### Navigate Back

Click **"Back to Dashboard"** to return.

---

## Act 5: AI Catches What Rules Can't (AI Similarity — Rule 5)

**CUJ 3 | Route: `/ai-similarity/INV-007/INV-008` | Persona: Invoice Approver**

This is the signature demo moment. Save it for the climax.

### Click Path

1. From the Dashboard, **click the row** for Invoice #7697 at BRED-1, Error Condition: `AI Similarity (92%)`.

### What You See

- **Page title**: "AI Similarity Analysis — Rule 5"
- **Red similarity score banner**: **92%** — HIGH SIMILARITY — "These invoices describe nearly identical work and may represent duplicate billing."
- **AI Analysis** card with four structured sections:
  - **OVERVIEW**: "Both invoices are from Subtech HVAC for site BRED-1 under Work Order #116165. They describe two service visits addressing the same underlying issue."
  - **SIMILARITIES FOUND** (5 bullet points):
    - Same complaint: Excessive water dripping from HVAC unit
    - Same finding: Pan not draining fast enough
    - Same fix: New 70x30 metal secondary drain pan installed
    - Same materials: 3/4" PVC pipe, 90/45 elbows, insulation
    - Same result: Pan watertight, no active leaks
  - **KEY DIFFERENCES** (4 bullet points):
    - Service Date: 09/08/2025 vs 09/12/2025 (4 days apart)
    - Labor Hours: 7 hrs vs 4 hrs
    - Total: $1,975.00 vs $1,245.00
    - Pan Cost: $150.00 vs $225.00
  - **CONCLUSION**: "Both invoices address the same issue with nearly identical solutions. Recommend vendor clarification on why two separate service calls were needed for the same repair."
- **Two invoice cards side by side** with line-item breakdowns (labor, tech, pan, hardware, truck charges) and the full descriptions
- **Action buttons**: Reject 7697, Reject 7698, Reject Both, **Request Vendor Clarification**, Dismiss Flag, Add Note

### Talking Points

> "This is where AI earns its keep. These two invoices don't share the same dollar amount. They don't even have the same labor hours. A simple field comparison would miss this completely."

> "But the AI read both descriptions and found that they describe the exact same repair: same complaint — water dripping. Same diagnosis — pan not draining. Same fix — new 70x30 metal drain pan. Same materials — PVC pipe, elbows, insulation. Same result — watertight, no leaks."

> "Two service calls, four days apart, for the same repair at the same site. That's $3,220 in combined billing for what looks like one job."

> "The AI doesn't just flag it — it explains exactly why. The approver sees the structured analysis and the side-by-side descriptions. They don't need to be an HVAC expert to spot the issue."

> "Notice the 'Request Vendor Clarification' button — the system can pre-populate a message template with the AI findings so the approver doesn't have to write it from scratch."

### Click Path (continued) — How It Works Panel

1. **Click the "How It Works — AI Semantic Detection Pipeline" toggle** to expand the technical explainer panel.

### What You See — How It Works

- **Five-step pipeline flow** rendered as a horizontal card sequence with arrow connectors:
  1. **Filter** (blue) — Only invoices in targeted GL codes enter the AI pipeline (Maintenance Expense, select HVAC Install codes). This eliminates ~80% of invoices before any AI processing.
  2. **Group** (purple) — Remaining invoices grouped by Vendor + Site ID. Comparisons only happen within the same group — a Subtech HVAC invoice at BRED-1 is never compared to a Octank Equipment Rentals invoice at GC-682.
  3. **Pass 1: Embeddings** (green) — Each new invoice's pre-computed embedding is compared against every historical invoice in its group via cosine similarity. Threshold: **0.70**. This is pairwise comparison, not clustering. Fast, free, runs in milliseconds.
  4. **Pass 2: Claude LLM** (red) — Only pairs above 0.70 go to the full LLM. Claude reads both descriptions, identifies specific similarities and differences, and produces a structured analysis. Threshold: **0.85**. Expensive but targeted — runs on ~15% of candidates.
  5. **Review** (amber) — Pairs above 0.85 land on the dashboard with the full AI explanation. Human approver makes the final call.

- **Three metric cards**:
  - **~85% Cost Reduction** — Two-pass architecture vs. running Claude on every pair
  - **60-Day Lookback** — Shorter than 90 days for structured rules; longer windows increase noise for semantic comparison without proportional catch rate
  - **Why Two Passes** — Speed + Depth. Embeddings find candidates fast. Claude explains why they match.

- **Five Key Design Decisions** listed with icons:
  1. GL code filter narrows the pool before any AI runs
  2. Pairwise comparison, not clustering — each new invoice vs. each historical invoice in the group
  3. Embeddings computed once at ingestion (Stage 0), reused for every future comparison
  4. The LLM explains, not just scores — the approver sees structured reasoning
  5. Human-in-the-loop — AI flags and explains, the human decides

### Talking Points (How It Works)

> "Let me open the hood and show you how the AI pipeline actually works. This is the explainer panel — it's built into the prototype for stakeholder demos."

> "Five steps, left to right. First, a GL code filter eliminates about 80% of invoices — we don't run AI on every invoice, only on maintenance and HVAC work where duplicate descriptions are a real risk."

> "Second, we group by Vendor plus Site ID. This is critical — we're not comparing every invoice against every other invoice. A Subtech HVAC repair at BRED-1 is only compared against other Subtech HVAC invoices at BRED-1. That's a much smaller pool."

> "Third, Pass 1: pre-computed embeddings. When an invoice arrives, we already computed its embedding during preprocessing. Now we just do fast vector math — cosine similarity against each historical invoice in the group. Anything below 70% similarity is dropped. This is milliseconds, nearly free."

> "Fourth, Pass 2: Claude on Bedrock. Only the pairs that survived the 70% gate — roughly 15% of candidates — get sent to the full LLM. Claude reads both descriptions, identifies what's similar, what's different, and produces the structured analysis you saw above. The bar is higher here: 85% to flag."

> "The result: we get the depth and explainability of an LLM, but we only pay for it on the pairs that actually need it. Roughly 85% cost reduction versus running Claude on everything."

> **Key architectural distinction:** "This is pairwise comparison, not clustering. We don't ask 'which invoices form groups of similar descriptions?' We ask 'does this specific new invoice look like any specific historical invoice in its vendor-site group?' That's a more precise question and avoids the false positives you get from loose clustering."

When done, **click the toggle again** to collapse the panel and return to the AI analysis view.

### Navigate Back

Click **"Back to Dashboard"** to return.

---

## Act 5b: One Invoice, Three Rules — Multi-Rule Detection

**CUJ 2 + CUJ 3 | Routes: `/dashboard` → `/invoice/INV-013` → `/compare/INV-013/INV-014` → `/ai-similarity/INV-013/INV-014` | Persona: Invoice Approver**

This act demonstrates the key architectural point that **all three detection engines run in parallel on every invoice** — and a single invoice can trigger multiple rules simultaneously. This is the "power moment" that ties the whole system together.

### Setup

> "Everything you've seen so far shows one rule per invoice. But in the real world, a suspicious invoice might set off multiple alarms. Let me show you what that looks like."

### Click Path

1. From the Dashboard, **scroll down to the Pinnacle Mechanical rows** at the bottom of the table.

### What You See — Dashboard

- **Five new rows** for two Pinnacle Mechanical invoices at site LAKE-2200:
  - **PM-9281** appears **three times** — once for each rule it triggered:
    - `Keyword: "Revised"` (Rule 3)
    - `Dup Date + Amount` (Rule 4)
    - `AI Similarity (94%)` (Rule 5)
  - **PM-9164** appears **twice** — it's the paired invoice:
    - `Dup Date + Amount` (Rule 4)
    - `AI Similarity (94%)` (Rule 5)
- Notice the AP Status column: PM-9281 is **PENDING**, PM-9164 is **COMPLETE** — the original was already approved

### Talking Points

> "Look at invoice PM-9281 from Pinnacle Mechanical. It appears on the dashboard three times — not because the system is broken, but because three independent detection engines all flagged it. Each row is a separate finding from a separate engine."

> "This is by design. The dashboard shows **one row per flag**, not one row per invoice. An approver needs to see every reason an invoice is suspicious, not just the first one the system found."

> "Engine A caught the word 'Revised' in the description. Engine B caught that PM-9281 and PM-9164 share the same date and amount. Engine C ran the AI semantic analysis and found 94% similarity in the work descriptions. Three engines, three independent findings, zero coordination needed — they all ran in parallel."

### Click Path (continued) — Rule 3 Detail

2. **Click the PM-9281 `Keyword: "Revised"` row** (the first of the three).

### What You See — Invoice Detail (Rule 3)

- **Page title**: "Invoice Detail — Rule 3: Keyword Match ("Revised")"
- **Amber banner** — note the extended error condition: "Invoice Description Contains "Revised" — May Be a Duplicate of a Prior Invoice. **Also flagged: Dup Date + Amount (Rule 4), AI Similarity 94% (Rule 5)**"
- **Invoice Description**: `Revised Invoice — See original invoice #PM-9164 for reference.` with **"Revised"** highlighted in yellow
- The description shows a Lennox RTU #3 compressor replacement — locked rotor, contactor pitted, full refrigerant recharge

### Talking Points

> "The error condition banner doesn't just show Rule 3 — it tells the approver that this invoice also triggered Rules 4 and 5. That's a triple-flag. The more rules an invoice triggers, the more confidence the approver has that something is wrong."

> "Read the description: this is a $2,650 compressor replacement on a Lennox rooftop unit. The word 'Revised' tells us a previous version of this invoice was already submitted. Let's go see the structural match."

### Navigate Back

Click **"Back to Dashboard"** to return.

### Click Path (continued) — Rule 4 Detail

3. **Click the PM-9281 `Dup Date + Amount` row** (the second of the three).

### What You See — Side-by-Side (Rule 4)

- **Page title**: "Side-by-Side Comparison — Rule 4: Duplicate Date + Amount"
- **Amber banner**: "Both invoices share the same Invoice Date (10/10/2025) and Amount ($2,650.00). **This pair also triggers Rule 3 ("Revised" keyword) and Rule 5 (94% AI Similarity) — a triple-rule flag.**"
- **Two invoice cards side by side**:
  - Left: **PM-9281 (Revised)** — 10/10/2025, PENDING, $2,650.00, WO# WO-44210
  - Right: **PM-9164 (Original)** — 10/10/2025, COMPLETE, $2,650.00, WO# WO-44210
- **Field Comparison Summary**: Vendor YES, Site YES, Work Order YES, Date **YES**, Total **YES** — every field matches
- The descriptions are virtually identical except PM-9281 has the "Revised Invoice" note

### Talking Points

> "Same date, same amount, same work order, same vendor, same site. Everything matches. The match reason banner calls out the triple-rule nature — this isn't just a date-amount match, it's also a revised invoice with 94% AI similarity."

> "The original (PM-9164) is already COMPLETE — meaning it was already approved and payment was issued or scheduled. If PM-9281 gets approved too, AnyCompany pays $5,300 for $2,650 of work."

### Navigate Back

Click **"Back to Dashboard"** to return.

### Click Path (continued) — Rule 5 Detail

1. **Click the PM-9281 `AI Similarity (94%)` row** (the third of the three).

### What You See — AI Similarity Analysis (Rule 5)

- **Page title**: "AI Similarity Analysis — Rule 5"
- **Red similarity score banner**: **94%** — HIGH SIMILARITY
- **AI Analysis** with structured sections:
  - **OVERVIEW**: "Both invoices are from Pinnacle Mechanical Services for site LAKE-2200... PM-9281 is marked as a 'Revised' version of PM-9164. This pair also triggers Rule 3 (keyword 'Revised') and Rule 4 (same date and amount) — a triple-rule flag."
  - **SIMILARITIES FOUND** (5 points): Same complaint (RTU #3 not cooling), same finding (compressor locked rotor), same fix (replaced compressor, contactor, filter drier), same materials (R-410A), same result (subcooling/superheat within spec)
  - **KEY DIFFERENCES**: Only the invoice label (Revised vs Original) and AP Status (PENDING vs COMPLETE)
  - **CONCLUSION**: "PM-9281 is a revised resubmission of PM-9164 with identical work description and amount. The original (PM-9164) is already COMPLETE. If both are paid, AnyCompany pays $5,300 for $2,650 of work."
- **Action buttons** include "Request Vendor Clarification" — the pre-populated message references site LAKE-2200 and Work Order #WO-44210

### Talking Points

> "94% similarity — the AI agrees with what the structured rules already told us. But notice what the AI adds that the other rules couldn't: it read both descriptions, confirmed they describe the exact same compressor replacement — same Lennox unit, same locked rotor finding, same R-410A recharge — and concluded this is a revised resubmission, not a second visit."

> "The AI conclusion is stronger than any single rule: 'If both are paid, AnyCompany pays $5,300 for $2,650 of work.' That's the bottom line, stated plainly."

> "This is the value of running all engines in parallel. Rule 3 said 'this says Revised.' Rule 4 said 'the date and amount match.' Rule 5 said 'the descriptions are 94% identical and here's exactly why.' Each rule adds confidence. Together they make this an open-and-shut case."

### The Architectural Takeaway

> "Let me step back and make the design point explicit. We don't route invoices through rules sequentially — 'if Rule 1 fires, skip Rule 2.' Every invoice runs through all three engines simultaneously. This matters for two reasons:"

> "First, **defense in depth**. A vendor who changes the amount slightly would evade Rule 4. But they can't change the work description enough to evade Rule 5 without it looking suspicious. Multiple rules covering different signals are harder to game than any single rule."

> "Second, **approver confidence**. An invoice flagged by one rule is worth a look. An invoice flagged by three rules is almost certainly a problem. The number of rules triggered is itself a signal."

### Navigate Back

Click **"Back to Dashboard"** to return.

---

## Act 6: "Revised" Invoice and Historical Search (Rule 3 + CUJ 5)

**CUJ 2 Path A + CUJ 5 | Routes: `/invoice/INV-004` then `/search` | Persona: Invoice Approver**

### Click Path

1. From the Dashboard, **click the row** for Invoice #7454 at DENNYS-7802, Error Condition: `Keyword: "Revised"`.

### What You See — Invoice Detail

- **Page title**: "Invoice Detail — Rule 3: Keyword Match ("Revised")"
- **Amber banner**: "Invoice Description Contains "Revised" — May Be a Duplicate of a Prior Invoice"
- In the description, **"Revised"** is highlighted in yellow: `Revised Invoice — See original invoice #7389 for reference.`
- **Action buttons** include **"Search for Original Invoice"** (blue button, unique to Rule 3)

### Click Path (continued)

2. **Click "Search for Original Invoice".**

### What You See — Historical Search

- **Page title changes to**: "Find Original Invoice"
- **Blue context banner**: "You are looking for the ORIGINAL version of a revised invoice from Subtech HVAC at site DENNYS-7802. Look for an earlier invoice with similar amount and scope."
- **Search filters are pre-populated**: Vendor = Subtech HVAC, Site = DENNYS-7802
- **Results auto-populated** — 2 invoices from that vendor/site:
  - Invoice #7455, 08/05/2025, $840.00, COMPLETE, WO# 111079
  - Invoice #7389, 07/22/2025, $840.00, **PAID**, WO# 111079 — this is the original

### Talking Points (Search)

> "Rule 3 catches the word 'Revised' in the description. That's a signal that this invoice replaces an earlier one — but was the earlier one already paid? If so, the company is being double-billed."

> "The system doesn't just flag it — it gives the approver a direct path to find the original. One click opens the historical search, pre-populated with the right vendor and site. The blue banner tells them exactly what they're looking for."

> "The historical invoice store holds 90 days of enriched records. The approver scans for the original by matching the date, amount, and scope. Invoice #7389 for $840.00 — same amount, earlier date, already PAID. That's the original."

### Click Path (continued)

1. **Check the box next to Invoice #7389.** Notice the button that appears says **"Compare with Revised Invoice"** — not a generic "View Selected". The system knows you came from a Rule 3 flag and adapts the action.
2. **Click "Compare with Revised Invoice".**

### What You See — Side-by-Side (Revised vs Original)

- **Page title**: "Side-by-Side Comparison — Rule 3: Revised vs Original"
- **Amber banner**: "Invoice #7454 contains the keyword "Revised" and may be a duplicate of this earlier invoice #7389 from the same vendor and site"
- **Two invoice cards side by side**:
  - Left: **Invoice 7454 (Revised)** — 08/05/2025, PENDING, $840.00, WO# 111079
  - Right: **Invoice 7389 (Original)** — 07/22/2025, **PAID**, $840.00, WO# 111079
  - Descriptions are nearly identical — the revised invoice has the extra line `Revised Invoice — See original invoice #7389 for reference.`
- **Field Comparison Summary**:
  - Vendor: YES (both Subtech HVAC)
  - Site: YES (both DENNYS-7802)
  - Work Order #: YES (both 111079)
  - Date: **NO** (08/05 vs 07/22 — two weeks apart)
  - Total: **YES** ($840.00 — exact same amount)
- **Rule 3-specific action buttons**:
  - **"Reject Revised Invoice"** — if the original was already paid and this is a duplicate submission
  - **"Approve Revised (Replaces Original)"** — if the revised invoice is a legitimate correction that supersedes the original
  - Plus the standard "Dismiss Flag" and "Add Note"

### Talking Points (Comparison)

> "Now the approver sees the complete picture. The original invoice #7389 was already PAID on July 22nd. Two weeks later, a 'revised' version shows up for the exact same amount, same work order, nearly identical description."

> "This is the critical question: is the revised invoice a legitimate correction — maybe fixing a line item or updating a PO number — or is it a duplicate submission hoping the original payment won't be noticed?"

> "Notice the action buttons are specific to this scenario. 'Reject Revised Invoice' if it's a duplicate. 'Approve Revised (Replaces Original)' if it's a legitimate correction — in that case, AP would need to reconcile against the original payment."

> "This is the full Rule 3 workflow, end to end: flag the keyword, search history, locate the original, compare side-by-side, make a decision. Five clicks from the dashboard to a resolution. No spreadsheets, no manual lookups, no context-switching."

---

## Act 7: Pipeline Health and Exception Handling (Admin)

**CUJ 4 | Routes: `/admin` → `/admin/review` → `/admin/review/EXC-001` | Persona: System Admin**

### Click Path

1. **Click "Pipeline Admin"** in the top navigation bar.

### What You See — Pipeline Admin Dashboard

- **Header**: "Pipeline Admin" with "Today's Run: 2025-10-15 06:00 AM" and green "OK" badge
- **Four summary cards**:
  - **142** Total Processed (blue)
  - **134** Passed Quality Gate (green)
  - **8** Failed Quality Gate (red)
  - **3** In Manual Review (amber)
- **Run History table** — last 5 days showing batch size, passed, failed, flagged counts. Notice:
  - 10/13 had 0 failures (good day)
  - 10/15 had 8 failures (worth investigating)
- **"View Manual Review Queue (3 pending)"** button with amber badge

### Talking Points

> "Behind the scenes, every invoice goes through a preprocessing stage before it reaches the detection engines. The system extracts text via OCR, normalizes vendor names, pulls work order numbers, tags keywords, parses line items, and computes description embeddings."

> "Not every invoice makes it through cleanly. Today, 8 of 142 failed the quality gate. 3 are still waiting for manual review."

> "This is the ops view — the admin monitors pipeline health, spots trends in failure rates, and ensures nothing falls through the cracks."

### Click Path (continued)

2. **Click "View Manual Review Queue".**

### What You See — Manual Review Queue

- **Header**: "Manual Review Queue" with "3 pending" badge
- **Filter dropdown**: Failure Reason (All, Unknown Vendor, OCR Failed, Missing Work Order, Low Confidence)
- **Queue table** with 3 items:
  - Invoice #8821 — "SubTech HVAC Refrigeration" — **Unknown Vendor** (orange badge)
  - Invoice #8834 — "(unreadable)" — **OCR Failed** (red badge)
  - Invoice #8839 — "Subtech HVAC" — **Missing Work Order** (yellow badge)

### Talking Points

> "Three different failure types. The first is a vendor name variant — 'SubTech HVAC Refrigeration' instead of 'Subtech HVAC'. The system didn't recognize it. The second is a completely unreadable PDF. The third is a clean invoice but no work order number could be extracted."

> "Each failure type has a different resolution path. Let's look at the vendor name issue."

### Click Path (continued)

3. **Click Invoice #8821** (the Unknown Vendor row).

### What You See — Exception Detail

- **Page title**: "Invoice Exception — #8821"
- **Red failure banner**: "Failure Reason: Unknown Vendor" — `"SubTech HVAC Refrigeration" does not match any canonical vendor ID. Closest match: SUBTECH_HVAC (85% confidence)`
- **Two-column layout**:
  - Left: **Original PDF** placeholder (gray box — "PDF rendering will be enabled in Phase 2")
  - Right: **Extracted Fields** — all editable:
    - Vendor (raw): "SubTech HVAC Refrigeration" (read-only)
    - Vendor (normalized): dropdown pre-set to "SUBTECH_HVAC" (the system's best guess)
    - Invoice #, Date, Amount, Site ID, Work Order #, GL Codes, Description — all pre-populated and editable
    - **Confidence bar**: 72% (yellow — below the green threshold)
- **Action buttons**: "Accept & Re-submit" (green), "Mark Unfixable" (red), "Add Note"

### Talking Points

> "The system already did the hard work — it extracted the fields, matched the vendor name to the closest canonical ID at 85% confidence, and pre-filled everything. The admin just needs to confirm the match and click 'Accept & Re-submit'."

> "Once re-submitted, the invoice runs through the quality gate again. If it passes, it enters the staging queue and gets processed by all three detection engines. Nothing gets lost."

> "For completely unreadable PDFs, the admin marks them as 'Unfixable' with a reason. That's logged for audit — the company can follow up with the vendor for a clearer copy."

> "This is the 'last mile' that separates a demo from a production system. In real deployments, 5-10% of invoices will have extraction issues. You need a human-in-the-loop for edge cases."

---

## Act 8: General Historical Search (CUJ 5 standalone)

**CUJ 5 Path B | Route: `/search` | Persona: Invoice Approver**

### Click Path

1. **Click "Search"** in the top navigation bar.

### What You See

- **Page title**: "Historical Invoice Search"
- **Search Filters** panel: Vendor, Site ID, Invoice # (partial match), Work Order #
- No results shown until you search

### Click Path (continued)

2. **Select Vendor = "Subtech HVAC"**, leave other filters empty, **click "Search"**.

### What You See

- **Results**: 8 invoices found — all Subtech HVAC invoices across all sites, sorted by date
- Each row shows: Invoice #, Date, Amount, Status (color-coded badges), WO#, Description preview
- **Checkboxes** on the left for multi-select

### Click Path (continued)

3. **Check two invoices** (e.g., #6130 and #6135) — a **"Compare Selected (2)"** button appears.

### Talking Points

> "The search page is the general-purpose lookup. It queries the 90-day historical invoice store with flexible filters."

> "The approver can also use this proactively — search a vendor's billing history at a site to look for patterns. Select any two invoices and compare them side-by-side."

> "This is the same search engine that powers the Rule 3 'find original' flow, just without the pre-populated context."

---

## Act 9: Ask AI — Natural Language Query Engine (Optional CUJ 6)

**CUJ 6 | Route: `/query` | Persona: Invoice Approver / Analyst**

This is the optional "one more thing" at the end of the demo. It demonstrates how a Strands agent on AgentCore could extend the system with a conversational interface.

### Setup

> "Everything you've seen so far — the dashboard, the drill-downs, the AI analysis — is served by a batch pipeline and a REST API. No agent required. But what if the approver could just *ask a question*?"

### Click Path

1. **Click "Ask AI"** in the top navigation bar (the brain icon).

### What You See

- **Page title**: "Invoice Query Engine" with a purple "Optional — Powered by Strands Agent + Claude on Bedrock" badge
- **Chat interface** with a welcome message: "I can help you explore flagged invoices, understand why invoices were flagged, check pipeline health..."
- **Six suggested query chips** below the chat area
- **Input field** at the bottom with a Send button

### Click Path (continued)

1. **Click the suggested query chip**: "Show me all flagged invoices for Subtech HVAC"

### What You See

- **Typing indicator** appears: "Querying invoice data..."
- After ~1.5 seconds, the agent responds with: "Found **7 flagged invoices** for Subtech HVAC across 3 sites" followed by a **formatted table** showing all 7 invoices with their rule, amount, AP status, and error condition.

### Click Path (continued)

1. **Click**: "Why was invoice 7697 flagged?"

### What You See

- Agent responds with a structured explanation: "Invoice #7697 was flagged by **Rule 5 — AI Similarity** with a **92% similarity score** against Invoice #7698." Then lists the similarities (same complaint, same fix, same materials, same result) and differences (dates, hours, totals). Ends with a recommendation.

### Click Path (continued)

1. **Click**: "Are there any spending patterns for Subtech HVAC?"

### What You See

- Agent responds with a **spending pattern analysis**: 9 invoices totaling $17,437 across 3 sites. Breaks down by site with a table. Highlights that 7 of 9 invoices were flagged — a 78% flag rate — and recommends a vendor review meeting.

### Talking Points

> "This is the same data that powers the dashboard — but now the approver can explore it conversationally. They don't need to navigate through pages and filters. They just ask."

> "The agent isn't doing anything magical — it's calling the same database queries that the REST API uses. The difference is that Claude interprets the question, decides which tools to call, and synthesizes a narrative response."

> "This becomes powerful for multi-step questions. 'Are there any patterns across this vendor?' requires querying flagged invoices, searching historical data, computing spending by site, and identifying trends. That's four tool calls and a synthesis step. The agent handles it in one shot."

> "In the prototype, the responses are simulated. In production, this would be a Strands agent on AgentCore Runtime, with tools that query Aurora PostgreSQL, and Claude on Bedrock generating the responses in real time."

> "This is a Phase 4 enhancement — optional. The core system delivers full value with CUJs 1-5. The agent adds value when there's demand for conversational access: approvers asking ad-hoc questions, analysts doing cross-site investigations, or a future Slack integration."

---

## Recap: The Three Engines

After walking through all the acts, summarize the architecture:

| Engine | Rules | Technique | Cost | What It Catches |
|--------|-------|-----------|------|-----------------|
| **A — Keyword Scanner** | 1, 3 | Regex on descriptions | Near zero | "Issue" (customer damage), "Revised" (duplicate of prior invoice) |
| **B — Structured Matcher** | 2, 4 | Field-level SQL-style comparison | Near zero | Same Work Order #, Same Date + Amount |
| **C — AI Semantic Analyzer** | 5 | Embeddings pre-screen + Claude full analysis | Low (per-pair LLM call) | Nearly identical work descriptions with different surface details |

> "Rules 1-4 are structured and deterministic — fast, cheap, auditable. Rule 5 is where AI adds unique value: catching duplicates that don't share any structured fields but describe the same work in slightly different words."

> "The two-pass AI approach — embeddings at 70% threshold, then Claude at 85% — means we only run the expensive LLM on about 15% of candidate pairs. That's roughly 85% cost savings versus running Claude on everything."

---

## Page Inventory Quick Reference

Use this to jump directly to any page during the demo:

| Page | URL | What It Shows |
|------|-----|---------------|
| Dashboard | `/dashboard` | Summary cards (17 flagged) + error report table (13 rows) with AP Status + Review Status columns |
| Invoice Detail (Rule 1) | `/invoice/INV-001` | Octank Equipment Rentals keyword "ISSUE" highlighted |
| Invoice Detail (Rule 3) | `/invoice/INV-004` | Subtech HVAC keyword "Revised" highlighted + "Search for Original" |
| Invoice Detail (Rule 3, multi-rule) | `/invoice/INV-013` | Pinnacle Mechanical "Revised" highlighted — also flagged by Rules 4 and 5 |
| Side-by-Side (Rule 2) | `/compare/INV-002/INV-003` | Duplicate Work Order #86341 comparison |
| Side-by-Side (Rule 4) | `/compare/INV-005/INV-006` | Duplicate Date + Amount comparison |
| Side-by-Side (Rule 4, multi-rule) | `/compare/INV-013/INV-014` | Duplicate Date + Amount — triple-rule flag (Rules 3, 4, 5) |
| AI Similarity (Rule 5) | `/ai-similarity/INV-007/INV-008` | 92% similarity score + AI analysis |
| AI Similarity (Rule 5, multi-rule) | `/ai-similarity/INV-013/INV-014` | 94% similarity score — triple-rule flag (Rules 3, 4, 5) |
| Pipeline Admin | `/admin` | Pipeline health, run history, 142 processed / 8 failed |
| Manual Review Queue | `/admin/review` | 3 pending exceptions (Unknown Vendor, OCR Failed, Missing WO) |
| Exception Detail | `/admin/review/EXC-001` | Unknown Vendor — editable fields + re-submit |
| Historical Search | `/search` | 9 invoices in 90-day archive, filter by vendor/site/WO |
| Search (from Rule 3) | `/search?vendor=Subtech+HVAC&site=DENNYS-7802&from_rule3=INV-004` | Pre-populated search for original of revised invoice |
| NL Query Engine | `/query` | Chat interface — ask natural language questions about invoice data (optional CUJ 6) |
