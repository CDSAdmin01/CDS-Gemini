import json
from typing import Any
from app.services.dataverse import DataverseService

dv = DataverseService()


def get_entity_meta(logical_name: str) -> tuple[str, set[str], dict[str, str]]:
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
                atype = item.get("AttributeType")
                if atype == "Lookup":
                    lookups[lname] = lname
                else:
                    creatable.add(lname)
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
            if not lookups or fk_col in lookups:
                payload[f"{fk_col}@odata.bind"] = target_ref

    filter_col = lookup_key_attr or primary_attr
    filter_val = (lookup_key_val or title_val).replace("'", "''")
    found = (
        dv.request("GET", f"{entity_set}?$filter={filter_col} eq '{filter_val}'&$select={id_field}", prefer_representation=False)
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
    print("=== Seeding Microsoft Purview ('The Gate Manager' Pillar of GovernanceFirst™) ===")

    # 1. Add / Update Dimension Header: Microsoft Purview — The GovernanceFirst™ Gate Manager
    upsert_dynamic(
        "cds_dimension_headers",
        "cds_dimension_headers",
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
    print("  [SEEDED] Dimension Header: Microsoft Purview — The GovernanceFirst™ Gate Manager")

    # 2. Seed Dataverse I-A-D Purview Gate Manager Policies (`cds_iad_configs`, domain="purview_gate_policies")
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
                "default_sensitivity_label": "Confidential \ Enterprise Regulated (PII/OT Masked)",
                "dlp_enforcement_mode": "BLOCK_UNCLASSIFIED_EGRESS",
                "supported_estates": [
                    "Microsoft Fabric / OneLake / Synapse",
                    "Databricks Unity Catalog (Azure / AWS / GCP)",
                    "Snowflake & BigQuery",
                    "Oracle, IBM Db2 & SQL Server"
                ],
                "checks": [
                    "Sensitivity Label & Classification Verified",
                    "Microsoft Purview DLP & Egress Guardrail Active",
                    "Cross-Catalog Lineage Synced (Purview <-> Unity Catalog <-> Dataverse)"
                ]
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
                "default_sensitivity_label": "Highly Confidential \ AI Grounding Restricted",
                "dlp_enforcement_mode": "REDACT_AND_AUDIT",
                "checks": [
                    "Purview Information Protection Label Inheritance in RAG",
                    "Zero-PII / Secret Prompt Scrubber Active",
                    "EU AI Act & ISO 42001 Audit Evidence Logged"
                ]
            }),
        },
    ]
    for cfg in purview_iad_rules:
        upsert_dynamic(
            "cds_iad_configs",
            "cds_iad_configs",
            "cds_iad_configid",
            cfg["cds_name"],
            cfg,
            lookup_key_attr="cds_name",
            lookup_key_val=cfg["cds_name"],
        )
    print(f"  [SEEDED] {len(purview_iad_rules)} Microsoft Purview Gate Manager I-A-D rules.")

    # 3. Attach a Microsoft Purview Gate Manager Asset (`cds_assets` & `cds_artifacts`) to every Backend Solution Header
    #    and roll up the updated cost into Dynamics 365 `products.standardcost` & `products.currentcost`!
    purview_assets_by_code = {
        "SOL-GRID-SCADA-01": {
            "asset_code": "AST-PURVIEW-GATE-01",
            "name": "Microsoft Purview Gate Manager — NERC-CIP Sensitivity Labels & Unified Map",
            "asset_type": "Purview Gate Manager & Lineage Asset",
            "annual_cost_usd": 1800.00,
            "inventory_unit": "Cross-Cloud Unified Data Map",
        },
        "SOL-AI-GATEWAY-02": {
            "asset_code": "AST-PURVIEW-GATE-02",
            "name": "Microsoft Purview AI Hub — Sensitivity Label Inheritance & Prompt DLP Gate",
            "asset_type": "Purview AI Gate Manager Asset",
            "annual_cost_usd": 2100.00,
            "inventory_unit": "Multi-Model AI & RAG Estate",
        },
        "SOL-NERC-VAULT-03": {
            "asset_code": "AST-PURVIEW-GATE-03",
            "name": "Microsoft Purview Compliance Manager — Automated Control Evidence & Audit Gate",
            "asset_type": "Purview Compliance Gate Asset",
            "annual_cost_usd": 1600.00,
            "inventory_unit": "7-Year Regulatory Evidence Store",
        },
    }

    sols_resp = dv.request("GET", "cds_solutions", prefer_representation=False)
    for sol in sols_resp.json().get("value", []):
        sid = sol["cds_solutionid"]
        bp_raw = sol.get("cds_blueprint_json") or "{}"
        try:
            bp = json.loads(bp_raw)
        except Exception:
            bp = {}
        sol_code = sol.get("cds_solution_code") or sol.get("cds_code") or bp.get("solution_code") or ""
        p_asset = purview_assets_by_code.get(sol_code)
        if not p_asset:
            continue

        prod_id = sol.get("_cds_product_id_value")
        gl_cc = sol.get("cds_gl_cost_center") or bp.get("gl_cost_center") or "CC-4100-DATA-PRODUCTS"
        sku = sol.get("cds_target_product_sku") or bp.get("target_product_sku") or ""

        ast_meta = {
            "asset_code": p_asset["asset_code"],
            "solution_code": sol_code,
            "target_product_sku": sku,
            "asset_type": p_asset["asset_type"],
            "annual_cost_usd": p_asset["annual_cost_usd"],
            "inventory_unit": p_asset["inventory_unit"],
            "gl_cost_center": gl_cc,
            "purview_gate_pillar": True,
        }
        binds: dict[str, str] = {"cds_solution_id": f"/cds_solutions({sid})"}
        if prod_id:
            binds["cds_product_id"] = f"/products({prod_id})"

        upsert_dynamic(
            "cds_assets",
            "cds_assets",
            "cds_assetid",
            p_asset["name"],
            {
                "cds_asset_code": p_asset["asset_code"],
                "cds_asset_type": p_asset["asset_type"],
                "cds_unit_cost": p_asset["annual_cost_usd"],
                "cds_standard_cost": p_asset["annual_cost_usd"],
                "cds_gl_cost_center": gl_cc,
                "cds_inventory_unit": p_asset["inventory_unit"],
                "cds_description": json.dumps(ast_meta),
            },
            binds=binds,
        )
        upsert_dynamic(
            "cds_artifacts",
            "cds_artifacts",
            "cds_artifactid",
            f"{p_asset['asset_code']} — {p_asset['name']}",
            {
                "cds_artifact_type": p_asset["asset_type"],
                "cds_description": json.dumps(ast_meta),
            },
            binds=binds,
        )

        # Recalculate rolled-up Solution Cost including the Purview Gate Manager asset & sync to Dynamics 365 Product
        all_assets = dv.request("GET", f"cds_assets?$filter=_cds_solution_id_value eq {sid}", prefer_representation=False).json().get("value", [])
        rolled_cost = 0.0
        for a in all_assets:
            try:
                m = json.loads(a.get("cds_description") or "{}")
            except Exception:
                m = {}
            rolled_cost += float(a.get("cds_unit_cost") or a.get("cds_standard_cost") or m.get("annual_cost_usd") or 0.0)

        if prod_id:
            try:
                dv.request(
                    "PATCH",
                    f"products({prod_id})",
                    json_body={"standardcost": rolled_cost, "currentcost": rolled_cost},
                    prefer_representation=False,
                )
            except Exception:
                pass
        print(f"  [PURVIEW ASSET] Attached {p_asset['asset_code']} to {sol_code} (New Rolled-Up Cost: ${rolled_cost:,.0f}/yr)")

    print("=== Microsoft Purview Gate Manager Pillar Seeding Complete! ===")


if __name__ == "__main__":
    main()
