import json
from typing import Any
from urllib.parse import quote
from app.services.dataverse import DataverseService

dv = DataverseService()


def upsert_iad(cfg_name: str, domain: str, label: str, order: int, payload: dict[str, Any]) -> str:
    q = quote(f"cds_name eq '{cfg_name}'", safe="= '()")
    found = (
        dv.request("GET", f"cds_iad_configs?$filter={q}&$select=cds_iad_configid", prefer_representation=False)
        .json()
        .get("value", [])
    )
    body = {
        "cds_name": cfg_name[:100],
        "cds_domain": domain[:80],
        "cds_label": label[:200],
        "cds_numeric_code": min(100, max(1, order)),
        "cds_display_order": order,
        "cds_is_active": True,
        "cds_payload_json": json.dumps(payload)[:50000],
    }
    if found:
        rec_id = found[0]["cds_iad_configid"]
        dv.request("PATCH", f"cds_iad_configs({rec_id})", json_body=body, prefer_representation=False)
        return rec_id
    resp = dv.request("POST", "cds_iad_configs", json_body=body)
    if not resp.ok:
        raise RuntimeError(f"Failed upserting cds_iad_configs ({cfg_name}): {resp.status_code} {resp.text}")
    return resp.json()["cds_iad_configid"]


def main() -> None:
    print("=== Seeding Public Storefront & Admin Studio Search Tags ===")
    tags = [
        # Public Storefront Persona & Capability Tags
        {
            "cfg_name": "tag_sf_purview_gate",
            "tag": "Microsoft Purview Gate Manager",
            "surface": "Storefront (/ui)",
            "target_tab": "storefront",
            "persona": "CISO / InfoSec & Compliance",
            "anchor": "#overview",
            "keywords": ["purview", "dlp", "ciso", "compliance", "sensitivity", "label", "audit", "soc2", "nerc-cip"],
            "description": "Central Gate Manager blocking unclassified egress and enforcing 7-year compliance lineage before any share activates.",
        },
        {
            "cfg_name": "tag_sf_zero_pii_ai",
            "tag": "Zero-PII Enterprise AI Gateway",
            "surface": "Storefront (/ui)",
            "target_tab": "storefront",
            "persona": "CISO & VP AI / Data",
            "anchor": "#discover",
            "keywords": ["zero-pii", "ai", "rag", "llm", "bedrock", "foundry", "vertex", "redaction", "token"],
            "description": "Pre-inference PII prompt redaction and hard per-agent token FinOps caps across OpenAI, Claude, Gemini & Llama.",
        },
        {
            "cfg_name": "tag_sf_byoc_finops",
            "tag": "Client-Funded BYOC ($0 Markup) & CBA ROI",
            "surface": "Storefront (/ui)",
            "target_tab": "storefront",
            "persona": "CFO / Cloud FinOps Director",
            "anchor": "#discover",
            "keywords": ["byoc", "finops", "cfo", "roi", "cba", "cost", "markup", "budget", "payback"],
            "description": "Deploy certified data & AI products onto your own cloud compute with $0 CDS markup and 3.6x-4.8x verified ROI.",
        },
        {
            "cfg_name": "tag_sf_vendor_agnostic",
            "tag": "Vendor-Agnostic (Fabric, Databricks, Snowflake & On-Prem)",
            "surface": "Storefront (/ui)",
            "target_tab": "storefront",
            "persona": "VP Data & Enterprise Architect",
            "anchor": "#discover",
            "keywords": ["fabric", "onelake", "databricks", "unity catalog", "snowflake", "on-prem", "sql", "oracle", "delta sharing"],
            "description": "Infrastructure-as-Data (I-A-D) deploys across whatever stack the client already owns without vendor lock-in.",
        },
        {
            "cfg_name": "tag_sf_14day_eval",
            "tag": "14-Day Zero-Copy Evaluation",
            "surface": "Storefront (/ui)",
            "target_tab": "storefront",
            "persona": "CEO / Executive Sponsor",
            "anchor": "#discover",
            "keywords": ["trial", "14-day", "evaluation", "sandbox", "zero-copy", "fast", "time-to-value"],
            "description": "Verify real production schemas and Purview policy gates in 14 days with zero data movement.",
        },
        # Admin Studio Screen Tags
        {
            "cfg_name": "tag_screen_scenarios",
            "tag": "Test Scenarios & QA Walkthroughs",
            "surface": "Admin Studio",
            "target_tab": "scenarios",
            "keywords": ["scenario", "qa", "trial", "demo", "grid", "scada", "purge", "cutover"],
            "description": "Seed end-to-end Dynamics 365 Lead + 14-day BYOC trial scenarios or purge test data.",
        },
        {
            "cfg_name": "tag_screen_catalog_hrs",
            "tag": "Product Catalog & Dev Hours Valuation (HRS)",
            "surface": "Admin Studio",
            "target_tab": "catalog",
            "keywords": ["product", "sku", "catalog", "hours", "hrs", "labor rate", "valuation", "cohort"],
            "description": "Publish products, map buyer cohorts, and calculate Development Hours x Labor Rate.",
        },
        {
            "cfg_name": "tag_screen_iad_tuner",
            "tag": "Infrastructure-as-Data (I-A-D) Tuner",
            "surface": "Admin Studio",
            "target_tab": "iad",
            "keywords": ["iad", "persona", "weights", "picklist", "cloud targets"],
            "description": "Configure Dataverse metadata rules, persona weights, and backend-agnostic cloud bindings.",
        },
        {
            "cfg_name": "tag_screen_trials_crm",
            "tag": "Live Trials & Dynamics 365 CRM Leads",
            "surface": "Admin Studio",
            "target_tab": "trials",
            "keywords": ["trials", "crm", "leads", "arr", "subscription", "auto-convert", "signals"],
            "description": "Monitor 14-day trials, mark paid conversions, and audit Dynamics 365 attribution signals.",
        },
        {
            "cfg_name": "tag_screen_rbac",
            "tag": "Admin RBAC Security Groups",
            "surface": "Admin Studio",
            "target_tab": "rbac",
            "keywords": ["rbac", "security", "permissions", "user group", "admin", "access control"],
            "description": "Manage TBL(UserID, UserGroup) assignments and role-based tab access levels.",
        },
        {
            "cfg_name": "tag_screen_solutions_gl",
            "tag": "Asset-Led Solutions & GL Accounting Roll-Up",
            "surface": "Admin Studio",
            "target_tab": "solutions",
            "keywords": ["solutions", "assets", "gl", "cost center", "margin", "accounting", "future asset value"],
            "description": "Manage solution headers, tracked IT artifacts, GL cost centers, and gross margin roll-ups.",
        },
        {
            "cfg_name": "tag_screen_purview_docgate",
            "tag": "3-Table Document Governance & Purview Gate Manager",
            "surface": "Admin Studio",
            "target_tab": "docgate",
            "keywords": ["purview", "dlp", "document gate", "compliance", "pii", "template", "info-sec", "nerc-cip"],
            "description": "Validate supporting documents against Microsoft Purview DLP & policy rules before provisioning.",
        },
        {
            "cfg_name": "tag_screen_marketing_utm",
            "tag": "Marketing & Multi-Select UTM Launch",
            "surface": "Admin Studio",
            "target_tab": "marketing",
            "keywords": ["marketing", "utm", "linkedin", "azure_cosell", "campaign", "broadcast", "newsletter"],
            "description": "Generate multi-select UTM links, copy LinkedIn/Email executive collateral, and send broadcasts.",
        },
        {
            "cfg_name": "tag_screen_marketing_calendar",
            "tag": "Campaign Calendar & Response Distribution Lists",
            "surface": "Admin Studio",
            "target_tab": "marketing_ops",
            "keywords": ["calendar", "schedule", "distribution list", "responders", "flight", "budget"],
            "description": "Schedule GTM campaign calendar milestones and inspect responder distribution lists.",
        },
        {
            "cfg_name": "tag_screen_marketing_tables",
            "tag": "Underlying Marketing Tables Editor",
            "surface": "Admin Studio",
            "target_tab": "marketing_tables",
            "keywords": ["mkt tables", "underlying tables", "marketing_campaigns", "marketing_calendar", "edit row"],
            "description": "Edit underlying Marketing records via structured form fields under Admin RBAC.",
        },
    ]

    for idx, t in enumerate(tags, start=1):
        upsert_iad(t["cfg_name"], "search_tags", t["tag"], idx, t)
    print(f"  [SEARCH TAGS] Seeded {len(tags)} Public Storefront & Admin Studio tags in `search_tags`.")


if __name__ == "__main__":
    main()
