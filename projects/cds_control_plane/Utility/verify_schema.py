import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.dataverse import DataverseService

EXPECTED_TABLES = {
    "cds_industry",
    "cds_buyer_persona",
    "cds_business_problem",
    "cds_product_intent_map",
    "cds_intent_signal",
    "cds_product_affinity",
    "cds_product_review",
    "cds_storefront_content",
    "cds_buyer_role",
    "cds_comfort_profile",
}

def main() -> None:
    dv = DataverseService()
    resp = dv.request("GET", "EntityDefinitions?$select=LogicalName,EntitySetName")
    resp.raise_for_status()
    entities = {
        item["LogicalName"]: item["EntitySetName"]
        for item in resp.json().get("value", [])
        if item["LogicalName"].startswith("cds_")
    }

    lines = ["=== Registered CDS Tables in Dataverse ==="]
    for logical in sorted(entities):
        lines.append(f"  {logical}  ->  {entities[logical]}")

    missing = sorted(EXPECTED_TABLES - set(entities.keys()))
    lines.append("")
    if missing:
        lines.append(f"MISSING TABLES ({len(missing)}): {', '.join(missing)}")
    else:
        lines.append("ALL 10 MARKETPLACE & STOREFRONT TABLES VERIFIED LIVE!")

    report = "\n".join(lines)
    print(report)
    out_file = ROOT / "verify_output.txt"
    out_file.write_text(report + "\n", encoding="utf-8")
    print(f"\nSaved verification report to: {out_file}")

if __name__ == "__main__":
    main()
