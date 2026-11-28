import json
import os
from typing import Any
from urllib.parse import quote
from app.services.dataverse import DataverseService

dv = DataverseService()


def check_entity_exists(entity_set: str) -> bool:
    try:
        r = dv.request("GET", f"{entity_set}?$top=1", prefer_representation=False)
        return r.ok
    except Exception:
        return False


def get_entity_meta(logical_name: str) -> tuple[str, set[str], dict[str, str]]:
    """Query Dataverse metadata using singular LogicalName and resolve exact @odata.bind navigation properties."""
    primary_attr = "cds_name"
    creatable: set[str] = set()
    lookups: dict[str, str] = {}
    try:
        m = dv.request(
            "GET",
            f"EntityDefinitions(LogicalName='{logical_name}')?$select=PrimaryNameAttribute",
            prefer_representation=False,
        )
        if m.ok:
            primary_attr = m.json().get("PrimaryNameAttribute") or "cds_name"

        a = dv.request(
            "GET",
            f"EntityDefinitions(LogicalName='{logical_name}')/Attributes?$select=LogicalName,AttributeType,IsValidForCreate",
            prefer_representation=False,
        )
        if a.ok:
            for item in a.json().get("value", []):
                if not item.get("IsValidForCreate"):
                    continue
                lname = item["LogicalName"]
                if item.get("AttributeType") != "Lookup":
                    creatable.add(lname)

        rel = dv.request(
            "GET",
            f"EntityDefinitions(LogicalName='{logical_name}')/ManyToOneRelationships?$select=ReferencingAttribute,ReferencingEntityNavigationPropertyName",
            prefer_representation=False,
        )
        if rel.ok:
            for r in rel.json().get("value", []):
                ref_attr = r.get("ReferencingAttribute")
                nav_prop = r.get("ReferencingEntityNavigationPropertyName")
                if ref_attr and nav_prop:
                    lookups[ref_attr] = nav_prop
    except Exception:
        pass
    return primary_attr, creatable, lookups


def upsert_dynamic(
    entity_set: str,
    logical_name: str,
    id_field: str,
    title_val: str,
    extra_fields: dict[str, Any],
    binds: dict[str, str] | None = None,
    lookup_key_attr: str | None = None,
    lookup_key_val: str | None = None,
) -> str:
    primary_attr, creatable, lookups = get_entity_meta(logical_name)
    payload: dict[str, Any] = {primary_attr: title_val[:200]}
    for k, v in extra_fields.items():
        if not creatable or k in creatable:
            payload[k] = v
    if binds:
        for fk_col, target_ref in binds.items():
            nav_prop = lookups.get(fk_col)
            if nav_prop:
                payload[f"{nav_prop}@odata.bind"] = target_ref

    filter_col = lookup_key_attr or primary_attr
    raw_val = (lookup_key_val or title_val).replace("'", "''")
    encoded_filter = quote(f"{filter_col} eq '{raw_val}'", safe="= '()")
    found = (
        dv.request("GET", f"{entity_set}?$filter={encoded_filter}&$select={id_field}", prefer_representation=False)
        .json()
        .get("value", [])
    )
    if found:
        rec_id = found[0][id_field]
        dv.request("PATCH", f"{entity_set}({rec_id})", json_body=payload, prefer_representation=False)
        return rec_id

    resp = dv.request("POST", entity_set, json_body=payload)
    if not resp.ok:
        raise RuntimeError(f"Failed creating {entity_set} ({title_val}): {resp.status_code} {resp.text}")
    return resp.json()[id_field]


def main() -> None:
    print("=== Seeding Asset-Led Data Catalog, Purview Gate Manager & Accounting Roll-Up ===")

    has_pricelevels = check_entity_exists("pricelevels")
    has_customer_assets = check_entity_exists("msdyn_customerassets")
    print(f"  [PROBE] Native Price Lists (`pricelevels`): {'ACTIVE' if has_pricelevels else 'NOT INSTALLED'}")
    print(f"  [PROBE] Native Customer Assets (`msdyn_customerassets`): {'ACTIVE' if has_customer_assets else 'NOT INSTALLED'}")

    currency_id = None
    try:
        cur_resp = dv.request("GET", "transactioncurrencies?$top=1&$select=transactioncurrencyid,isocurrencycode", prefer_representation=False)
        if cur_resp.ok and cur_resp.json().get("value"):
            currency_id = cur_resp.json()["value"][0]["transactioncurrencyid"]
    except Exception:
        pass

    pricelevel_id = None
    if has_pricelevels:
        try:
            pl_filter = quote("name eq 'CDS Enterprise Annual Subscription Price List'", safe="= '()")
            pl_found = dv.request(
                "GET",
                f"pricelevels?$filter={pl_filter}&$select=pricelevelid",
                prefer_representation=False,
            ).json().get("value", [])
            if pl_found:
                pricelevel_id = pl_found[0]["pricelevelid"]
            else:
                pl_body: dict[str, Any] = {"name": "CDS Enterprise Annual Subscription Price List"}
                if currency_id:
                    pl_body["transactioncurrencyid@odata.bind"] = f"/transactioncurrencies({currency_id})"
                pl_create = dv.request("POST", "pricelevels", json_body=pl_body)
                if pl_create.ok:
                    pricelevel_id = pl_create.json().get("pricelevelid")
            print(f"  [ACCOUNTING] Standard Price List ID: {pricelevel_id}")
        except Exception as pl_exc:
            print(f"  [WARN] Price List setup skipped: {pl_exc}")

    # 1. Seed Microsoft Purview ("The Gate Manager" pillar of GovernanceFirst™) Dimension & I-A-D Policies
    upsert_dynamic(
        "cds_dimension_headers",
        "cds_dimension_header",
        "cds_dimension_headerid",
        "Microsoft Purview — The GovernanceFirst™ Gate Manager",
        {
            "cds_slug": "purview-gate-manager",
            "cds_category": 715000000,
            "cds_icon_slug": "shield",
            "cds_summary_html": (
                "<p><strong>Microsoft Purview</strong> acts as the central <em>Gate Manager</em> of "
                "<strong>{{brand_methodology_name}}™</strong>—enforcing sensitivity labels, DLP policies, "
                "information protection, and unified data estate lineage across Azure, Databricks, AWS, GCP, Snowflake, and Oracle.</p>"
            ),
            "cds_default_playbook_html": (
                "<ul><li>Automated Microsoft Purview sensitivity classification &amp; PII/PHI label propagation</li>"
                "<li>Pre-provisioning Gate Check: blocks unlabelled or non-compliant shares before activation</li>"
                "<li>Unified Data Map lineage bridging Microsoft Purview, Unity Catalog, and Dataverse audit logs</li></ul>"
            ),
            "cds_display_order": 5,
            "cds_is_active": True,
        },
        lookup_key_attr="cds_slug",
        lookup_key_val="purview-gate-manager",
    )

    purview_iad_rules = [
        {
            "cds_name": "purview_gate_master_policy",
            "cds_domain": "purview_gate_policies",
            "cds_label": "Microsoft Purview Gate Manager — Mandatory Pre-Share Enforcement",
            "cds_numeric_code": 1,
            "cds_display_order": 1,
            "cds_is_active": True,
            "cds_payload_json": json.dumps({
                "enabled": True,
                "gate_role": "GovernanceFirst™ Central Gate Manager",
                "default_sensitivity_label": "Confidential \\ Enterprise Regulated (PII/OT Masked)",
                "dlp_enforcement_mode": "BLOCK_UNCLASSIFIED_EGRESS",
            }),
        },
        {
            "cds_name": "purview_gate_ai_copilot_policy",
            "cds_domain": "purview_gate_policies",
            "cds_label": "Microsoft Purview AI Hub — Copilot & Multi-Model Prompt DLP Gate",
            "cds_numeric_code": 2,
            "cds_display_order": 2,
            "cds_is_active": True,
            "cds_payload_json": json.dumps({
                "enabled": True,
                "gate_role": "AI Prompt & RAG Sensitivity Gate",
                "default_sensitivity_label": "Highly Confidential \\ AI Grounding Restricted",
                "dlp_enforcement_mode": "REDACT_AND_AUDIT",
            }),
        },
    ]
    for cfg in purview_iad_rules:
        upsert_dynamic(
            "cds_iad_configs",
            "cds_iad_config",
            "cds_iad_configid",
            cfg["cds_name"],
            cfg,
            lookup_key_attr="cds_name",
            lookup_key_val=cfg["cds_name"],
        )
    print("  [SEEDED] Microsoft Purview Gate Manager Dimension & I-A-D Policies.")

    # 2. Seed Asset-Led Data Catalog (Product -> Solution Header -> Solution Detail Assets + Purview Gate Asset + Cost Roll-Up)
    catalog_definitions = [
        {
            "sku": "CDS-GRID-TELEMETRY-V1",
            "annual_list_price": 54000.00,
            "solution_code": "SOL-GRID-SCADA-01",
            "solution_name": "Grid SCADA Sub-Minute Telemetry & NERC-CIP Lakehouse Solution",
            "gl_cost_center": "CC-4100-ENERGY-DATA",
            "gl_revenue_account": "REV-4010-SUBSCRIPTION-STREAM",
            "assets": [
                {
                    "asset_code": "AST-PURVIEW-GATE-01",
                    "name": "Microsoft Purview Gate Manager — NERC-CIP Sensitivity Labels & Unified Map",
                    "asset_type": "Purview Gate Manager & Lineage Asset",
                    "annual_cost_usd": 1800.00,
                    "inventory_unit": "Cross-Cloud Unified Data Map",
                },
                {
                    "asset_code": "AST-GRID-INGEST-01",
                    "name": "OT SCADA Event Hub / Kafka Micro-Batch Connector",
                    "asset_type": "Dataflow & Ingestion Pipeline",
                    "annual_cost_usd": 4200.00,
                    "inventory_unit": "Up to 250 Substations",
                },
                {
                    "asset_code": "AST-GRID-MASK-02",
                    "name": "Unity Catalog SHA-256 Meter & GPS Column Masking Policy",
                    "asset_type": "Governance & PII Masking Module",
                    "annual_cost_usd": 2800.00,
                    "inventory_unit": "Unlimited Columns / Metastore",
                },
                {
                    "asset_code": "AST-GRID-GOLD-03",
                    "name": "Gold Feeder Load 1-Min Schema Contract & Delta Share",
                    "asset_type": "Gold Data Product & Delta Share",
                    "annual_cost_usd": 3500.00,
                    "inventory_unit": "BYOC Zero-Copy Recipient",
                },
            ],
        },
        {
            "sku": "CDS-AI-GATEWAY-PACK-V1",
            "annual_list_price": 48000.00,
            "solution_code": "SOL-AI-GATEWAY-02",
            "solution_name": "GovernanceFirst™ Multi-Model AI Gateway & Zero-PII RAG Solution",
            "gl_cost_center": "CC-4200-ENTERPRISE-AI",
            "gl_revenue_account": "REV-4020-AI-GATEWAY-SUB",
            "assets": [
                {
                    "asset_code": "AST-PURVIEW-GATE-02",
                    "name": "Microsoft Purview AI Hub — Sensitivity Label Inheritance & Prompt DLP Gate",
                    "asset_type": "Purview AI Gate Manager Asset",
                    "annual_cost_usd": 2100.00,
                    "inventory_unit": "Multi-Model AI & RAG Estate",
                },
                {
                    "asset_code": "AST-AI-ROUTER-01",
                    "name": "Multi-Model AI Proxy (Foundry / Bedrock / Vertex / Llama)",
                    "asset_type": "AI Gateway & Token FinOps Engine",
                    "annual_cost_usd": 3900.00,
                    "inventory_unit": "Unlimited Business Units",
                },
                {
                    "asset_code": "AST-AI-REDACT-02",
                    "name": "Pre-Inference Zero-PII Prompt Scrubber & ACL Vector Index",
                    "asset_type": "AI Security & RAG Access Guardrail",
                    "annual_cost_usd": 3100.00,
                    "inventory_unit": "SOC2 / ISO 42001 Certified",
                },
                {
                    "asset_code": "AST-AI-LEDGER-03",
                    "name": "Immutable Prompt, MCP Tool & Citation Audit Ledger",
                    "asset_type": "Audit & Compliance Schema Asset",
                    "annual_cost_usd": 2200.00,
                    "inventory_unit": "7-Year Immutable Retention",
                },
            ],
        },
        {
            "sku": "CDS-NERC-AUDIT-VAULT-V1",
            "annual_list_price": 42000.00,
            "solution_code": "SOL-NERC-VAULT-03",
            "solution_name": "NERC-CIP & SOC2 Immutable Compliance Lineage Vault Solution",
            "gl_cost_center": "CC-4300-COMPLIANCE-VAULT",
            "gl_revenue_account": "REV-4030-GOVERNANCE-VAULT",
            "assets": [
                {
                    "asset_code": "AST-PURVIEW-GATE-03",
                    "name": "Microsoft Purview Compliance Manager — Automated Control Evidence & Audit Gate",
                    "asset_type": "Purview Compliance Gate Asset",
                    "annual_cost_usd": 1600.00,
                    "inventory_unit": "7-Year Regulatory Evidence Store",
                },
                {
                    "asset_code": "AST-VAULT-SINK-01",
                    "name": "Unity Catalog System Audit & Schema Drift Harvester",
                    "asset_type": "Lineage Harvester Pipeline",
                    "annual_cost_usd": 2900.00,
                    "inventory_unit": "15-Min Incremental Sync",
                },
                {
                    "asset_code": "AST-VAULT-HASH-02",
                    "name": "SHA-256 Tamper-Evident Evidence Chain & Auditor Unmasking",
                    "asset_type": "Regulatory Evidence & RBAC Asset",
                    "annual_cost_usd": 2600.00,
                    "inventory_unit": "Unlimited Read-Only Auditors",
                },
            ],
        },
    ]

    prods_resp = dv.request("GET", "products?$select=productid,productnumber,name,defaultuomid,defaultuomscheduleid", prefer_representation=False)
    prod_map = {p["productnumber"]: p for p in prods_resp.json().get("value", [])}

    for item in catalog_definitions:
        sku = item["sku"]
        prod = prod_map.get(sku)
        if not prod:
            print(f"  [WARN] Product SKU {sku} not found; skipping.")
            continue

        prod_id = prod["productid"]
        total_cost = sum(a["annual_cost_usd"] for a in item["assets"])
        list_price = item["annual_list_price"]
        gross_margin_usd = list_price - total_cost
        gross_margin_pct = round((gross_margin_usd / list_price) * 100, 1) if list_price else 0.0

        prod_patch: dict[str, Any] = {
            "standardcost": total_cost,
            "currentcost": total_cost,
            "price": list_price,
        }
        if pricelevel_id:
            prod_patch["pricelevelid@odata.bind"] = f"/pricelevels({pricelevel_id})"
        try:
            dv.request("PATCH", f"products({prod_id})", json_body=prod_patch, prefer_representation=False)
        except Exception as p_exc:
            print(f"  [WARN] Could not patch product financial fields for {sku}: {p_exc}")

        if pricelevel_id and prod.get("defaultuomid"):
            try:
                ppl_found = dv.request(
                    "GET",
                    f"productpricelevels?$filter=_productid_value eq {prod_id} and _pricelevelid_value eq {pricelevel_id}&$select=productpricelevelid",
                    prefer_representation=False,
                ).json().get("value", [])
                ppl_body = {
                    "amount": list_price,
                    "productid@odata.bind": f"/products({prod_id})",
                    "pricelevelid@odata.bind": f"/pricelevels({pricelevel_id})",
                    "uomid@odata.bind": f"/uoms({prod['defaultuomid']})",
                }
                if ppl_found:
                    dv.request("PATCH", f"productpricelevels({ppl_found[0]['productpricelevelid']})", json_body={"amount": list_price}, prefer_representation=False)
                else:
                    dv.request("POST", "productpricelevels", json_body=ppl_body, prefer_representation=False)
            except Exception:
                pass

        sol_financial_meta = {
            "solution_code": item["solution_code"],
            "target_product_sku": sku,
            "annual_list_price_usd": list_price,
            "rolled_up_cost_usd": total_cost,
            "gross_margin_usd": gross_margin_usd,
            "gross_margin_pct": gross_margin_pct,
            "gl_cost_center": item["gl_cost_center"],
            "gl_revenue_account": item["gl_revenue_account"],
            "accounting_feed_status": True,
            "purview_gate_enforced": True,
            "asset_count": len(item["assets"]),
        }
        sol_id = upsert_dynamic(
            "cds_solutions",
            "cds_solution",
            "cds_solutionid",
            item["solution_name"],
            {
                "cds_solution_code": item["solution_code"],
                "cds_code": item["solution_code"],
                "cds_target_product_sku": sku,
                "cds_standard_cost": total_cost,
                "cds_list_price": list_price,
                "cds_gross_margin_pct": gross_margin_pct,
                "cds_gl_cost_center": item["gl_cost_center"],
                "cds_blueprint_json": json.dumps(sol_financial_meta)[:50000],
            },
            binds={"cds_product_id": f"/products({prod_id})"},
        )

        for ast in item["assets"]:
            ast_meta = {
                "asset_code": ast["asset_code"],
                "solution_code": item["solution_code"],
                "target_product_sku": sku,
                "asset_type": ast["asset_type"],
                "annual_cost_usd": ast["annual_cost_usd"],
                "inventory_unit": ast["inventory_unit"],
                "gl_cost_center": item["gl_cost_center"],
                "lifecycle_status": "CERTIFIED_ACTIVE",
            }
            upsert_dynamic(
                "cds_assets",
                "cds_asset",
                "cds_assetid",
                ast["name"],
                {
                    "cds_asset_code": ast["asset_code"],
                    "cds_asset_type": ast["asset_type"],
                    "cds_unit_cost": ast["annual_cost_usd"],
                    "cds_standard_cost": ast["annual_cost_usd"],
                    "cds_gl_cost_center": item["gl_cost_center"],
                    "cds_inventory_unit": ast["inventory_unit"],
                    "cds_description": json.dumps(ast_meta),
                },
                binds={
                    "cds_solution_id": f"/cds_solutions({sol_id})",
                    "cds_product_id": f"/products({prod_id})",
                },
            )
            upsert_dynamic(
                "cds_artifacts",
                "cds_artifact",
                "cds_artifactid",
                f"{ast['asset_code']} — {ast['name']}",
                {
                    "cds_artifact_type": ast["asset_type"],
                    "cds_description": json.dumps(ast_meta),
                },
                binds={
                    "cds_solution_id": f"/cds_solutions({sol_id})",
                    "cds_product_id": f"/products({prod_id})",
                },
            )

        print(
            f"  [CATALOG] {item['solution_code']} -> SKU={sku} | Price=${list_price:,.0f} | "
            f"Rolled-Up Cost=${total_cost:,.0f} | Margin={gross_margin_pct}% | Assets={len(item['assets'])}"
        )

    print("=== Asset-Led Data Catalog, Purview Gate & Accounting Roll-Up Complete! ===")


if __name__ == "__main__":
    main()
