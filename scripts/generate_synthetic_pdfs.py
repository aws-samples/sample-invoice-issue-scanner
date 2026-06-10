# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Generate synthetic invoice PDFs for the prototype UI.

Produces 7 PDFs matching the filenames expected by the UI components.
All data is fictional - uses Octank Equipment Rentals, Subtech HVAC,
and Pinnacle Mechanical as vendor names.
"""

from fpdf import FPDF
from pathlib import Path
import random

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "prototype" / "ui" / "public" / "invoices"


def create_invoice_pdf(filename: str, data: dict):
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header - Vendor name and logo placeholder
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, data["vendor"], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, data["vendor_address"], new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, data["vendor_phone"], new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)

    # Invoice title
    pdf.set_font("Helvetica", "B", 14)
    pdf.set_text_color(180, 40, 40)
    pdf.cell(0, 10, "INVOICE", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(3)

    # Invoice metadata
    pdf.set_font("Helvetica", "B", 10)
    meta_fields = [
        ("Invoice #:", data["invoice_num"]),
        ("Date:", data["date"]),
        ("Due Date:", data.get("due_date", "Net 30")),
        ("Site ID:", data["site_id"]),
        ("Work Order:", data.get("work_order", "-")),
        ("Status:", data.get("status", "PENDING")),
    ]
    for label, value in meta_fields:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(35, 6, label)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, str(value), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    # Bill To
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, "Bill To:", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 5, "AnyCompany Facilities Management", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, "1200 Industrial Blvd, Suite 400", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, "Dallas, TX 75201", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)

    # Line items table header
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(240, 240, 240)
    col_widths = [20, 30, 60, 25, 25, 30]
    headers = ["DATE", "ACTIVITY", "DESCRIPTION", "QTY", "RATE", "AMOUNT"]
    for i, h in enumerate(headers):
        pdf.cell(col_widths[i], 7, h, border=1, fill=True)
    pdf.ln()

    # Line items
    pdf.set_font("Helvetica", "", 9)
    total = 0.0
    for item in data["line_items"]:
        amount = item["qty"] * item["rate"]
        total += amount
        pdf.cell(col_widths[0], 6, item["date"], border=1)
        pdf.cell(col_widths[1], 6, item["activity"], border=1)
        pdf.cell(col_widths[2], 6, item["description"][:35], border=1)
        pdf.cell(col_widths[3], 6, str(item["qty"]), border=1, align="C")
        pdf.cell(col_widths[4], 6, f"${item['rate']:.2f}", border=1, align="R")
        pdf.cell(col_widths[5], 6, f"${amount:.2f}", border=1, align="R")
        pdf.ln()

    # Total
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(155, 8, "BALANCE DUE", align="R")
    pdf.cell(35, 8, f"${total:.2f}", align="R")
    pdf.ln(10)

    # Issue/description field (for Rule 1 keyword detection)
    if data.get("issue_field"):
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "ISSUE:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 5, data["issue_field"])
        pdf.ln(5)

    # Description/notes
    if data.get("notes"):
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "Service Notes:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 5, data["notes"])

    # Footer
    pdf.ln(10)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(120, 120, 120)
    pdf.cell(0, 5, "This is a synthetic invoice generated for demonstration purposes only.", align="C")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pdf.output(str(OUTPUT_DIR / filename))
    print(f"  Generated: {filename}")


# --- Invoice Data Definitions ---

INVOICES = [
    {
        "filename": "us1-octank-equipment.pdf",
        "vendor": "Octank Equipment Rentals (North America), Inc.",
        "vendor_address": "2847 Commerce Way, Houston TX 77042",
        "vendor_phone": "(832) 555-0147",
        "invoice_num": "253326865-001",
        "date": "09/22/2025",
        "due_date": "10/22/2025",
        "site_id": "GC-682",
        "work_order": "-",
        "status": "COMPLETED",
        "issue_field": "CUSTOMER DAMAGE AND CLEANING - Crown broken, panel aero missing, fill cap cracked, GFCI damaged. Unit returned with heavy grease buildup requiring full decontamination. Issue: Customer site personnel caused damage during improper loading/unloading.",
        "notes": None,
        "line_items": [
            {"date": "09/18/25", "activity": "Parts", "description": "Crown", "qty": 1, "rate": 45.00},
            {"date": "09/18/25", "activity": "Parts", "description": "Panel Aero", "qty": 1, "rate": 28.50},
            {"date": "09/18/25", "activity": "Parts", "description": "Fill Cap", "qty": 1, "rate": 12.00},
            {"date": "09/18/25", "activity": "Parts", "description": "GFCI", "qty": 1, "rate": 18.50},
            {"date": "09/18/25", "activity": "Labor-Repair", "description": "Brandon W, 1.00 hr", "qty": 1, "rate": 175.00},
            {"date": "09/18/25", "activity": "Cleaning", "description": "Cleaning charge for grease", "qty": 1, "rate": 106.61},
        ],
    },
    {
        "filename": "us2-dup-field-ops-labor-1.pdf",
        "vendor": "Pinnacle Mechanical Services",
        "vendor_address": "915 N Central Expressway, Plano TX 75074",
        "vendor_phone": "(469) 555-0283",
        "invoice_num": "6130",
        "date": "03/03/2025",
        "due_date": "04/02/2025",
        "site_id": "POOG-1001",
        "work_order": "86341",
        "status": "COMPLETE",
        "issue_field": None,
        "notes": "Installed two door closers, two door sweeps, replaced EC motors on walk-in cooler, installed strip curtains on receiving dock, performed condenser cleaning on RTU-3.\n\nRef: Work Order #86341",
        "line_items": [
            {"date": "03/03/25", "activity": "Labor", "description": "Door closers install (2x)", "qty": 2, "rate": 185.00},
            {"date": "03/03/25", "activity": "Labor", "description": "Door sweeps install (2x)", "qty": 2, "rate": 95.00},
            {"date": "03/03/25", "activity": "Labor", "description": "EC motor replacement, walk-in", "qty": 1, "rate": 450.00},
            {"date": "03/03/25", "activity": "Material", "description": "Strip curtains, receiving dock", "qty": 1, "rate": 320.00},
            {"date": "03/03/25", "activity": "Labor", "description": "Condenser cleaning RTU-3", "qty": 1, "rate": 275.00},
            {"date": "03/03/25", "activity": "Travel", "description": "Truck charge", "qty": 1, "rate": 145.00},
        ],
    },
    {
        "filename": "us2-dup-field-ops-labor-2.pdf",
        "vendor": "Pinnacle Mechanical Services",
        "vendor_address": "915 N Central Expressway, Plano TX 75074",
        "vendor_phone": "(469) 555-0283",
        "invoice_num": "6135",
        "date": "03/04/2025",
        "due_date": "04/03/2025",
        "site_id": "POOG-1001",
        "work_order": "86346",
        "status": "PENDING_APPROVAL",
        "issue_field": None,
        "notes": "Installed two door closers, two door sweeps, replaced EC motors on walk-in cooler, installed strip curtains on receiving dock, performed condenser cleaning on RTU-3.\n\nRef: Work Order #86341",
        "line_items": [
            {"date": "03/04/25", "activity": "Labor", "description": "Door closers install (2x)", "qty": 2, "rate": 185.00},
            {"date": "03/04/25", "activity": "Labor", "description": "Door sweeps install (2x)", "qty": 2, "rate": 95.00},
            {"date": "03/04/25", "activity": "Labor", "description": "EC motor replacement, walk-in", "qty": 1, "rate": 450.00},
            {"date": "03/04/25", "activity": "Material", "description": "Strip curtains, receiving dock", "qty": 1, "rate": 320.00},
            {"date": "03/04/25", "activity": "Labor", "description": "Condenser cleaning RTU-3", "qty": 1, "rate": 275.00},
            {"date": "03/04/25", "activity": "Travel", "description": "Truck charge", "qty": 1, "rate": 145.00},
        ],
    },
    {
        "filename": "us4-subtech-hvac-dennys-1.pdf",
        "vendor": "Subtech HVAC & Refrigeration",
        "vendor_address": "4730 E Fwy Rd #110, Madison CA 94401",
        "vendor_phone": "(650) 555-0192",
        "invoice_num": "7454",
        "date": "10/12/2025",
        "due_date": "11/11/2025",
        "site_id": "DENNYS-7802",
        "work_order": "91205",
        "status": "COMPLETE",
        "issue_field": None,
        "notes": "Make: CARRIER | Model: 50TC-D08 | Serial: 3918G53588\n\nService Call: #HVAC - Customer reports unit not dripping from drain. Checked refrigerant levels, found producing issue at condenser. Condensate drain clear, working fine. Exterior AC evaporator clean. No producing issue noted at fan motor or compressor. System operational at departure.\n\nTech: M. Santos | Arrived 08:15 | Departed 10:30",
        "line_items": [
            {"date": "10/12/25", "activity": "Service Call", "description": "HVAC diagnostic and repair", "qty": 1, "rate": 95.00},
            {"date": "10/12/25", "activity": "Labor", "description": "Tech labor, 2.25 hrs", "qty": 1, "rate": 393.75},
            {"date": "10/12/25", "activity": "Material", "description": "Refrigerant R-410A, 2 lbs", "qty": 2, "rate": 45.00},
            {"date": "10/12/25", "activity": "Travel", "description": "Truck charge", "qty": 1, "rate": 85.00},
        ],
    },
    {
        "filename": "us4-subtech-hvac-dennys-2.pdf",
        "vendor": "Subtech HVAC & Refrigeration",
        "vendor_address": "4730 E Fwy Rd #110, Madison CA 94401",
        "vendor_phone": "(650) 555-0192",
        "invoice_num": "7461",
        "date": "10/14/2025",
        "due_date": "11/13/2025",
        "site_id": "DENNYS-7802",
        "work_order": "91205",
        "status": "PENDING_APPROVAL",
        "issue_field": None,
        "notes": "Make: CARRIER | Model: 50TC-D08 | Serial: 3918G53588\n\nService Call: #HVAC - Customer reports unit not dripping from drain. Checked refrigerant levels, found producing issue at condenser. Condensate drain clear, working fine. Exterior AC evaporator clean. No producing issue noted at fan motor or compressor. System operational at departure.\n\nTech: R. Vasquez | Arrived 09:00 | Departed 11:15",
        "line_items": [
            {"date": "10/14/25", "activity": "Service Call", "description": "HVAC diagnostic and repair", "qty": 1, "rate": 95.00},
            {"date": "10/14/25", "activity": "Labor", "description": "Tech labor, 2.25 hrs", "qty": 1, "rate": 393.75},
            {"date": "10/14/25", "activity": "Material", "description": "Refrigerant R-410A, 2 lbs", "qty": 2, "rate": 45.00},
            {"date": "10/14/25", "activity": "Travel", "description": "Truck charge", "qty": 1, "rate": 85.00},
        ],
    },
    {
        "filename": "us5-subtech-hvac-1.pdf",
        "vendor": "Subtech HVAC & Refrigeration",
        "vendor_address": "4730 E Fwy Rd #110, Madison CA 94401",
        "vendor_phone": "(650) 555-0192",
        "invoice_num": "8839",
        "date": "10/15/2025",
        "due_date": "11/14/2025",
        "site_id": "BRED-1",
        "work_order": "",
        "status": "PENDING_APPROVAL",
        "issue_field": None,
        "notes": "Enhancement-Labor: Repaired compressor fan motor, tested system operation. Found capacitor failed causing motor overheat. Replaced capacitor and verified amp draw within spec.\n\nEnhancement-Material: Fan motor, capacitor, electrical connectors",
        "line_items": [
            {"date": "10/15/25", "activity": "Labor", "description": "Compressor fan motor repair", "qty": 1, "rate": 520.00},
            {"date": "10/15/25", "activity": "Material", "description": "Fan motor assembly", "qty": 1, "rate": 285.00},
            {"date": "10/15/25", "activity": "Material", "description": "Capacitor + connectors", "qty": 1, "rate": 68.00},
            {"date": "10/15/25", "activity": "Travel", "description": "Truck charge", "qty": 1, "rate": 87.00},
        ],
    },
    {
        "filename": "us5-subtech-hvac-2.pdf",
        "vendor": "Subtech HVAC & Refrigeration",
        "vendor_address": "4730 E Fwy Rd #110, Madison CA 94401",
        "vendor_phone": "(650) 555-0192",
        "invoice_num": "PM-9164",
        "date": "09/28/2025",
        "due_date": "10/28/2025",
        "site_id": "LAKE-2200",
        "work_order": "88910",
        "status": "COMPLETE",
        "issue_field": None,
        "notes": "Make: LENNOX | Model: LGH120H4BM | Serial: 6321W08744\n\nPerformed scheduled PM on rooftop unit. Inspected belts, filters, electrical connections. Cleaned condenser coils. Measured refrigerant pressures - within spec. Replaced air filters (4x MERV-13). System operating normally.",
        "line_items": [
            {"date": "09/28/25", "activity": "PM Labor", "description": "Scheduled maintenance, RTU", "qty": 3, "rate": 175.00},
            {"date": "09/28/25", "activity": "Material", "description": "MERV-13 filters (4x)", "qty": 4, "rate": 42.50},
            {"date": "09/28/25", "activity": "Material", "description": "Coil cleaner concentrate", "qty": 1, "rate": 35.00},
            {"date": "09/28/25", "activity": "Travel", "description": "Truck charge", "qty": 1, "rate": 85.00},
        ],
    },
]

# Exception-specific invoices (Manual Review Queue scenarios)
EXCEPTION_INVOICES = [
    {
        "filename": "exc-unknown-vendor.pdf",
        "vendor": "SubTech HVAC Refrigeration",
        "vendor_address": "4730 E Fwy Rd #110, Madison CA 94401",
        "vendor_phone": "(650) 555-0192",
        "invoice_num": "8821",
        "date": "10/14/2025",
        "due_date": "11/13/2025",
        "site_id": "PORR-1001",
        "work_order": "92841",
        "status": "PENDING",
        "issue_field": None,
        "notes": "Enhancement-Material: Pre and post survey, chemically cleaning condensers\nEnhancement-Labor: Installed two door sweeps, removed and installed two door closers",
        "line_items": [
            {"date": "10/14/25", "activity": "Labor", "description": "Door sweeps install (2x)", "qty": 2, "rate": 95.00},
            {"date": "10/14/25", "activity": "Labor", "description": "Door closers install (2x)", "qty": 2, "rate": 185.00},
            {"date": "10/14/25", "activity": "Labor", "description": "Condenser chemical cleaning", "qty": 1, "rate": 450.00},
            {"date": "10/14/25", "activity": "Material", "description": "Chemical cleaner concentrate", "qty": 1, "rate": 320.00},
            {"date": "10/14/25", "activity": "Labor", "description": "Pre/post survey inspection", "qty": 1, "rate": 275.00},
            {"date": "10/14/25", "activity": "Travel", "description": "Truck charge", "qty": 1, "rate": 145.00},
        ],
    },
    {
        "filename": "exc-ocr-failed.pdf",
        "vendor": "Subtech HVAC & Refrigeration",
        "vendor_address": "4730 E Fwy Rd #110, Madison CA 94401",
        "vendor_phone": "(650) 555-0192",
        "invoice_num": "8834",
        "date": "10/15/2025",
        "due_date": "11/14/2025",
        "site_id": "BRED-1",
        "work_order": "93102",
        "status": "PENDING",
        "issue_field": None,
        "notes": "Preventive maintenance on rooftop HVAC unit. Replaced filters, checked refrigerant levels, cleaned evaporator coils.",
        "line_items": [
            {"date": "10/15/25", "activity": "PM Labor", "description": "RTU preventive maintenance", "qty": 2, "rate": 175.00},
            {"date": "10/15/25", "activity": "Material", "description": "MERV-13 filters (2x)", "qty": 2, "rate": 42.50},
            {"date": "10/15/25", "activity": "Travel", "description": "Truck charge", "qty": 1, "rate": 85.00},
        ],
    },
    {
        "filename": "exc-missing-wo.pdf",
        "vendor": "Subtech HVAC & Refrigeration",
        "vendor_address": "4730 E Fwy Rd #110, Madison CA 94401",
        "vendor_phone": "(650) 555-0192",
        "invoice_num": "8839",
        "date": "10/15/2025",
        "due_date": "11/14/2025",
        "site_id": "BRED-1",
        "work_order": "",
        "status": "PENDING",
        "issue_field": None,
        "notes": "Enhancement-Labor: Repaired compressor fan motor, tested system operation. Found capacitor failed causing motor overheat. Replaced capacitor and verified amp draw within spec.\n\nEnhancement-Material: Fan motor, capacitor, electrical connectors",
        "line_items": [
            {"date": "10/15/25", "activity": "Labor", "description": "Compressor fan motor repair", "qty": 1, "rate": 520.00},
            {"date": "10/15/25", "activity": "Material", "description": "Fan motor assembly", "qty": 1, "rate": 285.00},
            {"date": "10/15/25", "activity": "Material", "description": "Capacitor + connectors", "qty": 1, "rate": 68.00},
            {"date": "10/15/25", "activity": "Travel", "description": "Truck charge", "qty": 1, "rate": 87.00},
        ],
    },
]


if __name__ == "__main__":
    all_invoices = INVOICES + EXCEPTION_INVOICES
    print(f"Generating {len(all_invoices)} synthetic invoice PDFs...")
    print(f"Output: {OUTPUT_DIR}\n")
    for inv in all_invoices:
        create_invoice_pdf(inv.pop("filename"), inv)
    print("\nDone.")
