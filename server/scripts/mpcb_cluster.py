"""Derive the Nagpur cluster mix (area x sector x scale x category) from the public MPCB
hazardous-waste inventory for Nagpur district.

Source: https://www.mpcb.gov.in/sites/default/files/inventory-2021/Nagpur.pdf
Usage:  pdftotext -layout Nagpur.pdf nagpur.txt && python scripts/mpcb_cluster.py nagpur.txt

Only aggregate fields leave this script: industrial area, a sector label derived from the
product description, scale (SSI/MSI/LSI) and pollution category. Unit names, plot numbers,
phone numbers and emails are read only to split entries and are never written out.
"""

from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "jodgati" / "data" / "nagpur_cluster_mix.csv"

AREAS = [  # first match wins; order matters (Wanadongri sits on Hingna Road)
    ("MIHAN", r"\bMIHAN\b|\bSEZ\b"),
    ("Wanadongri", r"WANADONGRI|WANADONGARI"),
    ("Hingna MIDC", r"HINGN?A"),
    ("Butibori MIDC", r"BUTIBORI"),
    ("Kalmeshwar MIDC", r"KALMESHWAR"),
    ("Umred MIDC", r"UMRED"),
    ("Kamptee", r"KAMPTEE|KAMTHI"),
    ("Saoner", r"SAONER"),
    ("Nagpur city", r"NAGPUR"),
]
SECTORS = [  # (label, keywords in the product description), first match wins
    ("Power plant", r"POWER|THERMAL|ELECTRICITY"),
    ("Steel and metals", r"STEEL|IRON|INGOT|BILLET|ROLLING|FERRO|ALLOY|FORG|CASTING|FOUNDRY|WIRE|PIPE|GALVANI|ALUMIN|ZINC|COPPER"),
    ("Textiles", r"COTTON|YARN|SPINNING|TEXTILE|FABRIC|GINNING|POLYESTER|FIBRE|FIBER"),
    ("Pharma", r"PHARMA|DRUG|TABLET|CAPSULE|FORMULATION|BULK DRUG|API\b"),
    ("Chemicals", r"CHEMICAL|ACID|SOLVENT|PAINT|RESIN|PESTICIDE|FERTILI|DYE|INK|OXIDE|ADHESIVE|SOAP|DETERGENT"),
    ("Food and agro", r"FOOD|OIL|EDIBLE|SOYA|DAL|FLOUR|RICE|MILK|DAIRY|BEVERAGE|SUGAR|SPICE|BISCUIT|SNACK|FEED|SOLVENT EXTRACTION"),
    ("Plastics and rubber", r"PLASTIC|POLYMER|HDPE|PVC|MOULD|RUBBER|TYRE|WOVEN SACK|FILM|PET\b|PREFORM"),
    ("Automotive and engineering", r"AUTO|VEHICLE|ENGINE|GEAR|MACHIN|COMPONENT|FABRICATION|FASTENER|BOLT|NUT|SPRING|BEARING|PUMP|TRACTOR"),
    ("Electrical and electronics", r"ELECTRIC|ELECTRONIC|TRANSFORMER|CABLE|BATTERY|PANEL|MOTOR|E-WASTE|LAMP"),
    ("Paper and packaging", r"PAPER|BOARD|CORRUGAT|PACKAG|CARTON|PRINTING"),
    ("Cement and minerals", r"CEMENT|LIME|MINERAL|GLASS|CERAMIC|REFRACTOR|COAL|MANGANESE"),
    ("Recycling and waste", r"RECYCL|WASTE|USED OIL|REPROCESS|INCINERAT|CHWTSDF|TSDF"),
    ("Healthcare", r"HOSPITAL|BIO-MEDICAL|BIOMEDICAL|MEDICAL"),
]
ENTRY = re.compile(r"^\s*Nagpur\s+(\d+)\s")


def entries(text: str):
    block: list[str] = []
    for line in text.splitlines():
        if ENTRY.match(line) and block:
            yield block
            block = []
        if ENTRY.match(line) or block:
            block.append(line)
    if block:
        yield block


def classify(block: list[str]) -> dict | None:
    joined = " ".join(block).upper()
    # Product text sits in the third column; take roughly characters 41 to 66 of each line.
    product = " ".join(line[41:66] for line in block).upper()
    address = " ".join(line[17:42] for line in block).upper()
    # Every address ends in "Dist. Nagpur", so look for a named estate anywhere first.
    named = [(n, rx) for n, rx in AREAS if n != "Nagpur city"]
    area = next((n for n, rx in named if re.search(rx, address)), None) or \
        next((n for n, rx in named if re.search(rx, joined)), None) or "Nagpur city"
    sector = next((name for name, rx in SECTORS if re.search(rx, product)), None) or \
        next((name for name, rx in SECTORS if re.search(rx, joined)), "Other")
    scale = re.search(r"Ind\s*Scale\s*:\s*([LMS]SI)", " ".join(block), re.IGNORECASE)
    cat = re.search(r"Ind\s*Type\s*:\s*(Red|Orange|Green|White)", " ".join(block), re.IGNORECASE)
    return {"area": area, "sector": sector, "scale": scale[1].upper() if scale else "",
            "category": cat[1].title() if cat else ""}


def main(path: str) -> None:
    rows = [classify(b) for b in entries(Path(path).read_text(encoding="utf-8", errors="replace"))]
    rows = [r for r in rows if r]
    counts = Counter((r["area"], r["sector"], r["scale"], r["category"]) for r in rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["area", "sector", "scale", "category", "units"])
        for key, n in sorted(counts.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0])):
            w.writerow([*key, n])
    by_area = Counter(r["area"] for r in rows)
    print(len(rows), "entries;", dict(by_area.most_common()))
    for area in ("Hingna MIDC", "Butibori MIDC", "MIHAN", "Wanadongri"):
        top = Counter(r["sector"] for r in rows if r["area"] == area).most_common(5)
        print(" ", area, top)
    print("wrote", OUT)


if __name__ == "__main__":
    main(sys.argv[1])
