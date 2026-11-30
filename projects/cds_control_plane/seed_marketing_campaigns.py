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
    print("=== Seeding Go-To-Market (GTM) Campaigns & Executive Collateral ===")

    campaigns = [
        {
            "cfg_name": "mkt_camp_cfo_finops_2026",
            "campaign_code": "CAMP-CFO-FINOPS-2026",
            "name": "CFO FinOps & Build-vs-Buy ROI Accelerator",
            "target_persona": "CFO / Budget Director",
            "target_sku": "CDS-GRID-TELEMETRY-V1",
            "utm_source": "linkedin",
            "utm_medium": "paid_social",
            "utm_campaign": "cfo_finops_2026",
            "landing_path": "/ui#discover",
            "value_hook": "Client-funded BYOC compute ($0 CDS markup), hard spend caps & 3.6x-4.8x verified ROI with 2.8-month payback.",
            "linkedin_post": (
                "Cloud and AI bills shouldn't be a blank check.\n\n"
                "Most enterprise data teams spend 6-9 months building custom pipelines only to get hit with runaway compute overruns.\n\n"
                "With Clear Data Solutions' GovernanceFirst™ Data Marketplace, you deploy certified lakehouse & AI products directly onto your own cloud compute (BYOC)—with hard FinOps caps, zero infrastructure markup, and 3.6x+ verified ROI in under 3 weeks.\n\n"
                "Model your exact CBA & payback live ->"
            ),
            "email_subject": "Cut data & AI TCO by 45% with hard FinOps caps (2.8-mo payback)",
            "email_body": (
                "Hi {{FirstName}},\n\n"
                "Finance leaders we speak with share one frustration: cloud data and AI pilots start small and quickly turn into unbudgeted compute and token sprawl.\n\n"
                "Clear Data Solutions eliminates that risk with Infrastructure-as-Data (I-A-D):\n"
                "- Zero-markup client-funded compute (BYOC Delta Sharing)\n"
                "- Hard per-workload spend & token caps enforced at the control plane\n"
                "- Pre-calibrated 3-year CBA & ROI models backed by Dataverse audit trails\n\n"
                "Explore the interactive ROI simulator here: {{CampaignUrl}}\n\n"
                "Best,\nPierre Godard\nClear Data Solutions Inc."
            ),
        },
        {
            "cfg_name": "mkt_camp_purview_gate_2026",
            "campaign_code": "CAMP-PURVIEW-GATE-2026",
            "name": "Microsoft Purview Gate Manager & Zero-PII Enterprise AI",
            "target_persona": "CISO / InfoSec & Compliance Officer",
            "target_sku": "CDS-AI-GATEWAY-PACK-V1",
            "utm_source": "azure_cosell",
            "utm_medium": "marketplace",
            "utm_campaign": "purview_gate_2026",
            "landing_path": "/ui#overview",
            "value_hook": "Microsoft Purview acts as the central Gate Manager—enforcing sensitivity labels, DLP egress blocks, and 7-year audit lineage before any share or AI prompt executes.",
            "linkedin_post": (
                "InfoSec shouldn't have to choose between blocking AI innovation and risking PII leakage.\n\n"
                "In our GovernanceFirst™ architecture, Microsoft Purview operates as the central Gate Manager:\n"
                "1. Automated sensitivity label & DLP policy checks before any share activates\n"
                "2. Pre-inference zero-PII prompt redaction across OpenAI, Claude, Gemini & Llama\n"
                "3. 7-year immutable compliance lineage for SOC2, NERC-CIP & ISO 42001\n\n"
                "See how GovernanceFirst™ + Microsoft Purview works in production ->"
            ),
            "email_subject": "How Microsoft Purview Gate Manager stops shadow AI & PII leaks on Day 1",
            "email_body": (
                "Hi {{FirstName}},\n\n"
                "Unclassified data shares and unmonitored LLM prompts are the #1 audit finding across regulated enterprises this year.\n\n"
                "Clear Data Solutions embeds Microsoft Purview as the mandatory Gate Manager across Databricks Unity Catalog, Microsoft Fabric, AWS, and Snowflake—blocking unclassified egress and logging immutable audit evidence automatically.\n\n"
                "Inspect the GovernanceFirst™ architecture: {{CampaignUrl}}\n\n"
                "Best,\nPierre Godard\nClear Data Solutions Inc."
            ),
        },
        {
            "cfg_name": "mkt_camp_iad_lakehouse_2026",
            "campaign_code": "CAMP-IAD-LAKEHOUSE-2026",
            "name": "Databricks Unity Catalog & Zero-Copy I-A-D Accelerator",
            "target_persona": "VP Data & Analytics / Enterprise Architect",
            "target_sku": "CDS-NERC-AUDIT-VAULT-V1",
            "utm_source": "databricks_partner",
            "utm_medium": "cosell",
            "utm_campaign": "iad_lakehouse_2026",
            "landing_path": "/ui#discover",
            "value_hook": "Replace brittle Terraform/IaC tenant sprawl with declarative Infrastructure-as-Data (I-A-D) and zero-copy Delta Sharing in 14 days.",
            "linkedin_post": (
                "Stop maintaining duplicated Terraform/Bicep state files for every data consumer.\n\n"
                "Clear Data Solutions provisions enterprise data products via Infrastructure-as-Data (I-A-D): entitlements, SHA-256 column masks, and Delta Sharing recipients live as governed Dataverse metadata records—deploying into your Unity Catalog metastore in 14 days without copying a single byte.\n\n"
                "Test your workload against our Persona & Architecture Advisor ->"
            ),
            "email_subject": "Zero-copy Delta Sharing in 14 days (without IaC script sprawl)",
            "email_body": (
                "Hi {{FirstName}},\n\n"
                "If your data engineering team spends more time maintaining custom ingestion plumbing and per-tenant IaC scripts than shipping gold data products, our Infrastructure-as-Data (I-A-D) control plane can cut time-to-production by 65%.\n\n"
                "Run a quick workload profile against our I-A-D Decision Engine: {{CampaignUrl}}\n\n"
                "Best,\nPierre Godard\nClear Data Solutions Inc."
            ),
        },
    ]

    for idx, c in enumerate(campaigns, start=1):
        upsert_iad(c["cfg_name"], "marketing_campaigns", c["name"], idx, c)
    print(f"  [SEEDED] {len(campaigns)} Go-To-Market campaigns in `marketing_campaigns`.")
    print("=== Marketing Campaign Seeding Complete! ===")


if __name__ == "__main__":
    main()
