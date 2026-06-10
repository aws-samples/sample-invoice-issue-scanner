# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Generate synthetic invoice data for the AI Similarity PoC.

Creates ~20 realistic HVAC/maintenance invoices with 3 planted near-duplicate
pairs that should be caught by the AI similarity detection (Engine C).

Usage:
    uv run python db/seed/generate_invoices.py
    uv run python db/seed/generate_invoices.py --count 60
"""

import argparse
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

OUTPUT_PATH = Path(__file__).parent / "invoices_generated.json"
ENRICHED_PATH = Path(__file__).parent.parent.parent / "prototype" / "data" / "enriched-invoices.json"

VENDORS = [
    {"normalized": "SUBTECH_HVAC", "raw": "Subtech HVAC", "labor_rate": 140, "tech_rate": 80, "truck": 140},
    {"normalized": "PINNACLE_MECHANICAL", "raw": "Pinnacle Mechanical Services", "labor_rate": 185, "tech_rate": 95, "truck": 150},
    {"normalized": "APEX_PLUMBING", "raw": "Apex Plumbing & Mechanical", "labor_rate": 155, "tech_rate": 85, "truck": 125},
    {"normalized": "OCTANK_EQUIPMENT", "raw": "Octank Equipment Rentals (North America), Inc.", "labor_rate": 175, "tech_rate": 0, "truck": 0},
]

SITES = [
    {"id": "BRED-1", "address": "2930 Bristol St, Costa Mesa CA 92626"},
    {"id": "DENNYS-7802", "address": "2525 N. Hollywood Way, Burbank CA 91505"},
    {"id": "POOG-1001", "address": "1200 Main St, Poughkeepsie NY 12601"},
    {"id": "LAKE-2200", "address": "1450 Lakeshore Blvd, Lake Worth FL 33460"},
    {"id": "PALM-3100", "address": "8200 Palm Pkwy, Orlando FL 32836"},
    {"id": "NORTH-450", "address": "450 N Michigan Ave, Chicago IL 60611"},
    {"id": "WEST-2800", "address": "2800 W Sahara Ave, Las Vegas NV 89102"},
    {"id": "SOUTH-1600", "address": "1600 Market St, Philadelphia PA 19103"},
]

GL_CODES_HVAC = [
    "COGS Install Expense : Maintenance Expense - P3 HVAC Technology",
    "COGS Install Expense : Outsourced Labor - P3 - HVAC Technology",
]

GL_CODES_GENERAL = [
    "COGS Install Expense : Maintenance Expense - P2 Mechanical",
    "COGS Install Expense : Outsourced Labor - P1",
]

SERVICE_TEMPLATES = [
    {
        "category": "compressor_replacement",
        "descriptions": [
            "RTU #{unit} not cooling. Found compressor #{comp} locked rotor, contactor pitted. Removed and replaced compressor, contactor, and filter drier. Evacuated, pressure tested, and recharged system with R-410A. Verified subcooling and superheat within spec. Unit operational.",
            "Rooftop unit #{unit} failed to cool. Diagnosed compressor #{comp} seized, contactor burned. Replaced compressor, contactor, and liquid line drier. Pulled vacuum, pressure tested, charged with R-410A refrigerant. Confirmed superheat and subcooling in range.",
            "RTU #{unit} cooling failure. Compressor #{comp} grounded — locked rotor detected. Swapped compressor, replaced contactor and filter drier. System evacuated and recharged with R-410A. Superheat/subcooling verified within manufacturer spec.",
        ],
        "materials": ["Scroll compressor", "Contactor", "Filter drier", "R-410A refrigerant"],
        "labor_hours": (4, 7),
        "amount_range": (2200, 3500),
    },
    {
        "category": "drain_pan_repair",
        "descriptions": [
            "Excessive water dripping from unit. Owner noticed bulging of pan previously installed. Pan not draining fast enough, excess condensate overflow risk. Installed new 70x30 metal secondary drain pan. Remade condensate drain with correct slope. Insulated exposed lines. Ran new 3/4 PVC pipe with 90 and 45 degree elbows. Pan watertight, no active leaks.",
            "Water leaking from HVAC unit onto ceiling below. Found drain pan warped and not draining properly. Replaced with new 70x30 galvanized drain pan. Re-piped condensate drain with proper slope using 3/4 PVC. Insulated all new piping. Tested — no leaks observed.",
            "Called for water dripping from rooftop unit. Existing drain pan cracked and overflowing. Installed new metal secondary pan (70x30). Replaced condensate drain line with 3/4 PVC pipe, added proper elbows for slope. Insulated piping. Pan confirmed watertight.",
        ],
        "materials": ["70x30 metal drain pan", "3/4 PVC pipe", "90/45 elbows", "Insulation tape"],
        "labor_hours": (3, 7),
        "amount_range": (1100, 2200),
    },
    {
        "category": "condenser_cleaning",
        "descriptions": [
            "Condenser cleaning and inspection. Checked refrigerant levels, cleaned coils, inspected electrical connections. Replaced air filter. All systems operating normally.",
            "Scheduled condenser maintenance. Chemically cleaned condenser coils, verified refrigerant charge, inspected contactors and capacitors. Replaced dirty air filters. System running within spec.",
            "Routine condenser service. Applied chemical cleaner to coils, checked superheat and subcooling, tightened electrical connections. Noted minor corrosion on disconnect — flagged for next visit.",
        ],
        "materials": ["Coil cleaner solution", "Replacement air filter"],
        "labor_hours": (2, 4),
        "amount_range": (600, 1400),
    },
    {
        "category": "thermostat_repair",
        "descriptions": [
            "Unit not maintaining set temperature. Recalibrated thermostat, verified sensor readings. Replaced faulty sensor. System operating within normal range after repair.",
            "Temperature complaints from tenant. Found thermostat reading 4 degrees high. Replaced temperature sensor, recalibrated thermostat. Verified unit cycling correctly at setpoint.",
            "HVAC not reaching set temp. Diagnosed bad thermistor on return air sensor. Replaced sensor, recalibrated stat. Confirmed system holding setpoint within 1 degree.",
        ],
        "materials": ["Thermostat sensor", "Wiring harness"],
        "labor_hours": (1, 3),
        "amount_range": (400, 900),
    },
    {
        "category": "belt_replacement",
        "descriptions": [
            "Belt squealing on AHU #{unit}. Found drive belt cracked and glazed. Replaced belt, checked alignment and tension. Inspected bearings — no play detected. Unit running quietly.",
            "Air handler #{unit} making noise. Belt worn and slipping. Installed new drive belt, adjusted tension, aligned pulleys. Checked motor amp draw — within nameplate. Quiet operation restored.",
        ],
        "materials": ["Drive belt", "Belt tension gauge"],
        "labor_hours": (1, 2),
        "amount_range": (350, 700),
    },
    {
        "category": "refrigerant_leak",
        "descriptions": [
            "Unit #{unit} low on refrigerant. Located leak at service valve stem. Tightened valve cores, added refrigerant to restore charge. Checked for additional leaks with electronic detector — none found.",
            "RTU #{unit} not cooling adequately. Found system 2 lbs low on R-410A. Leak detected at Schrader valve. Replaced valve cores, recharged system. Verified pressures and temperatures.",
        ],
        "materials": ["R-410A refrigerant", "Valve cores", "Nitrogen"],
        "labor_hours": (2, 4),
        "amount_range": (800, 1800),
    },
    {
        "category": "electrical_repair",
        "descriptions": [
            "Unit #{unit} not starting. Found blown contactor and burned wiring at compressor terminal. Replaced contactor, re-terminated compressor leads. Checked amp draw on startup — normal.",
            "No-cool call on RTU #{unit}. Contactor welded closed, evidence of arcing on T2 terminal. Replaced contactor, installed new wire from disconnect to unit. Confirmed proper operation.",
        ],
        "materials": ["Contactor", "10 AWG wire", "Wire nuts"],
        "labor_hours": (2, 4),
        "amount_range": (600, 1500),
    },
    {
        "category": "filter_change",
        "descriptions": [
            "Quarterly filter change and system inspection. Replaced {count} air filters, checked belt tension, verified refrigerant charge. All systems operating normally.",
            "Scheduled PM visit. Changed {count} MERV-13 filters, inspected belts and bearings, checked electrical connections. System clean and operational.",
        ],
        "materials": ["MERV-13 air filter (20x25x4)"],
        "labor_hours": (1, 2),
        "amount_range": (300, 700),
    },
]

# Near-duplicate pairs with hand-crafted different descriptions for same work
PLANTED_DUPLICATES = [
    {
        "vendor_idx": 0, "site_idx": 4,  # Subtech @ PALM-3100
        "category": "compressor_replacement",
        "day_gap": 5, "amount_diff": 150,
        "desc1": "RTU #3 not cooling. Found compressor #2 locked rotor, contactor pitted. Removed and replaced compressor, contactor, and filter drier. Evacuated system, pressure tested to 500 PSI, and recharged with R-410A. Verified subcooling at 12F and superheat at 8F — within spec. Unit back online and cooling.",
        "desc2": "Service call for no-cool on rooftop unit 3. Diagnosed failed scroll compressor (locked rotor on megohm test) and burned contactor. Installed new Copeland ZP51 compressor, new contactor, replaced liquid line filter drier. Triple-evacuated to 300 microns, charged system with 8.5 lbs R-410A per nameplate. Confirmed normal operation — superheat and subcooling within manufacturer tolerance.",
    },
    {
        "vendor_idx": 1, "site_idx": 5,  # Pinnacle @ NORTH-450
        "category": "drain_pan_repair",
        "day_gap": 3, "amount_diff": 80,
        "desc1": "Water dripping from HVAC unit into dining area below. Found secondary drain pan corroded and overflowing. Removed old pan, installed new 70x30 galvanized metal pan. Re-ran condensate drain with 3/4 PVC using proper slope. Added P-trap and insulated all new piping. Flood-tested — no leaks, proper drainage confirmed.",
        "desc2": "Called out for ceiling water damage under rooftop unit. Source: failed secondary condensate pan — rusted through with standing water. Replaced with new 70x30 metal pan. Rebuilt condensate drain piping (3/4 inch PVC, 90-degree and 45-degree elbows for correct pitch). Wrapped all exposed pipe with foam insulation. Water-tested pan — holds, drains correctly, zero leaks.",
    },
    {
        "vendor_idx": 2, "site_idx": 6,  # Apex @ WEST-2800
        "category": "condenser_cleaning",
        "day_gap": 7, "amount_diff": 0,
        "desc1": "Scheduled condenser maintenance. Applied Viper Venom coil cleaner to outdoor condenser coils, rinsed thoroughly. Checked refrigerant charge — superheat and subcooling normal. Tightened electrical connections at contactor and disconnect. Replaced 20x25x4 air filter. System operating within spec.",
        "desc2": "Quarterly PM visit for rooftop condenser service. Chemically cleaned condenser coils (heavy buildup from cottonwood season). Verified refrigerant pressures are within range. Inspected electrical — contactors and capacitors OK, tightened loose wire at L2 terminal. Changed return air filter. All readings normal, unit cycling properly.",
    },
]


def generate_invoice_id(idx: int) -> str:
    return f"INV-{idx:03d}"


def generate_invoice_num(vendor_idx: int) -> str:
    prefixes = ["", "", "AP-", "253"]
    prefix = prefixes[vendor_idx]
    return f"{prefix}{random.randint(5000, 99999)}"


def pick_description(category: str, **kwargs) -> str:
    template_group = next(t for t in SERVICE_TEMPLATES if t["category"] == category)
    desc = random.choice(template_group["descriptions"])
    desc = desc.replace("#{unit}", str(random.randint(1, 8)))
    desc = desc.replace("#{comp}", str(random.randint(1, 3)))
    desc = desc.replace("{count}", str(random.randint(3, 6)))
    return desc


def generate_work_order() -> str:
    return str(random.randint(100000, 999999))


def build_invoice(idx: int, vendor_idx: int, site_idx: int, category: str,
                  base_date: date, amount_override: float = None) -> dict:
    vendor = VENDORS[vendor_idx]
    site = SITES[site_idx]
    template = next(t for t in SERVICE_TEMPLATES if t["category"] == category)

    service_date = base_date
    invoice_date = base_date + timedelta(days=random.randint(2, 7))

    if amount_override:
        amount = amount_override
    else:
        amount = random.uniform(*template["amount_range"])
        amount = round(amount / 5) * 5  # Round to nearest $5

    labor_hours = random.randint(*template["labor_hours"])
    description = pick_description(category)
    work_order = generate_work_order()

    gl_codes = GL_CODES_HVAC if category in ["compressor_replacement", "drain_pan_repair", "refrigerant_leak", "electrical_repair"] else GL_CODES_GENERAL

    return {
        "invoice_id": generate_invoice_id(idx),
        "invoice_num": generate_invoice_num(vendor_idx),
        "vendor_raw": vendor["raw"],
        "vendor_normalized": vendor["normalized"],
        "site_id": site["id"],
        "site_address": site["address"],
        "invoice_date": invoice_date.isoformat(),
        "service_date": service_date.isoformat(),
        "amount": amount,
        "status": random.choice(["PENDING", "PENDING_APPROVAL", "COMPLETE", "PAID"]),
        "customer_responsible": False,
        "work_orders": [work_order],
        "gl_codes_distinct": gl_codes,
        "description_raw": description,
        "description_cleaned": description,
        "keyword_tags": {"has_keyword_issue": False, "has_keyword_revised": False},
        "labor_summary": {
            "total_labor_hours": labor_hours,
            "total_tech_hours": labor_hours if vendor["tech_rate"] > 0 else 0,
            "labor_rate": vendor["labor_rate"],
            "tech_rate": vendor["tech_rate"] if vendor["tech_rate"] > 0 else None,
        },
        "materials": [{"item": m, "unit_price": None} for m in template["materials"]],
        "extraction_confidence": round(random.uniform(0.88, 0.97), 2),
        "line_items": [],
        "_metadata": {"category": category, "is_planted_duplicate": False},
    }


PROTOTYPE_KEEP = {
    "INV-001",  # Octank @ GC-682 (standalone, no match expected)
    "INV-002", "INV-003",  # Subtech @ POOG-1001 (same vendor+site pair)
    "INV-007", "INV-008",  # Subtech @ BRED-1 (known duplicate pair)
    "INV-013", "INV-014",  # Pinnacle @ LAKE-2200 (known duplicate pair)
}


def load_prototype_invoices() -> list:
    """Load a subset of enriched invoices from prototype data."""
    if not ENRICHED_PATH.exists():
        print(f"  Warning: {ENRICHED_PATH} not found, skipping prototype invoices")
        return []

    data = json.loads(ENRICHED_PATH.read_text())
    invoices = [inv for inv in data.get("invoices", []) if inv["invoice_id"] in PROTOTYPE_KEEP]

    cleaned = []
    for inv in invoices:
        embedding = inv.get("description_embedding", [])
        if isinstance(embedding, list) and len(embedding) > 0 and isinstance(embedding[-1], str):
            embedding = []

        cleaned.append({
            "invoice_id": inv["invoice_id"],
            "invoice_num": inv["invoice_num"],
            "vendor_raw": inv["vendor_raw"],
            "vendor_normalized": inv["vendor_normalized"],
            "site_id": inv["site_id"],
            "site_address": inv["site_address"],
            "invoice_date": inv["invoice_date"],
            "service_date": inv["service_date"],
            "amount": inv["amount"],
            "status": inv["status"],
            "customer_responsible": inv.get("customer_responsible", False),
            "work_orders": inv.get("work_orders", []),
            "gl_codes_distinct": inv.get("gl_codes_distinct", []),
            "description_raw": inv.get("description_raw", ""),
            "description_cleaned": inv.get("description_cleaned", ""),
            "keyword_tags": inv.get("keyword_tags", {}),
            "labor_summary": inv.get("labor_summary", {}),
            "materials": inv.get("materials", []),
            "extraction_confidence": inv.get("extraction_confidence", 0.90),
            "line_items": inv.get("line_items", []),
            "_metadata": {"category": "prototype_original", "is_planted_duplicate": False},
        })
    return cleaned


def generate(target_count: int = 60):
    """Generate synthetic invoice corpus."""
    random.seed(42)

    # Start with prototype invoices
    prototype_invoices = load_prototype_invoices()
    print(f"  Loaded {len(prototype_invoices)} prototype invoices")

    all_invoices = list(prototype_invoices)
    next_idx = 15  # Prototype uses INV-001 through INV-014

    # Generate random non-duplicate invoices to fill the corpus
    base_date = date(2025, 7, 1)
    filler_count = target_count - len(prototype_invoices) - (len(PLANTED_DUPLICATES) * 2)

    for i in range(max(0, filler_count)):
        vendor_idx = random.randint(0, len(VENDORS) - 1)
        site_idx = random.randint(0, len(SITES) - 1)
        category = random.choice(SERVICE_TEMPLATES)["category"]
        day_offset = random.randint(0, 90)
        inv_date = base_date + timedelta(days=day_offset)

        inv = build_invoice(next_idx, vendor_idx, site_idx, category, inv_date)
        all_invoices.append(inv)
        next_idx += 1

    # Plant near-duplicate pairs
    for pair in PLANTED_DUPLICATES:
        vendor_idx = pair["vendor_idx"]
        site_idx = pair["site_idx"]
        category = pair["category"]
        template = next(t for t in SERVICE_TEMPLATES if t["category"] == category)

        base = base_date + timedelta(days=random.randint(10, 70))
        amount1 = round(random.uniform(*template["amount_range"]) / 5) * 5
        amount2 = amount1 + pair["amount_diff"]
        work_order = generate_work_order()

        inv1 = build_invoice(next_idx, vendor_idx, site_idx, category, base, amount1)
        inv1["work_orders"] = [work_order]
        inv1["_metadata"]["is_planted_duplicate"] = True
        inv1["status"] = "PENDING_APPROVAL"
        inv1["description_raw"] = pair["desc1"]
        inv1["description_cleaned"] = pair["desc1"]
        all_invoices.append(inv1)
        next_idx += 1

        inv2 = build_invoice(next_idx, vendor_idx, site_idx, category,
                            base + timedelta(days=pair["day_gap"]), amount2)
        inv2["work_orders"] = [work_order]
        inv2["_metadata"]["is_planted_duplicate"] = True
        inv2["_metadata"]["duplicate_of"] = inv1["invoice_id"]
        inv2["status"] = "PENDING_APPROVAL"
        inv2["description_raw"] = pair["desc2"]
        inv2["description_cleaned"] = pair["desc2"]
        all_invoices.append(inv2)
        next_idx += 1

    print(f"  Generated {len(all_invoices)} total invoices")
    print(f"    - {len(prototype_invoices)} from prototype")
    print(f"    - {len(PLANTED_DUPLICATES) * 2} planted near-duplicates")
    print(f"    - {len(all_invoices) - len(prototype_invoices) - len(PLANTED_DUPLICATES) * 2} random filler")

    output = {
        "_metadata": {
            "generated_at": date.today().isoformat(),
            "total_invoices": len(all_invoices),
            "planted_duplicate_pairs": len(PLANTED_DUPLICATES),
            "source": "generate_invoices.py",
        },
        "invoices": all_invoices,
    }

    OUTPUT_PATH.write_text(json.dumps(output, indent=2, default=str))
    print(f"  Output: {OUTPUT_PATH}")
    return all_invoices


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic invoice data")
    parser.add_argument("--count", type=int, default=20, help="Target invoice count")
    args = parser.parse_args()

    print("\n=== Generating Synthetic Invoice Data ===\n")
    generate(args.count)
    print("\n=== Done ===")
