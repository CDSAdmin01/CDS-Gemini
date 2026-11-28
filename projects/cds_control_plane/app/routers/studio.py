import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel
from app.change_control import SupportingDocumentation, validate_and_log_change_doc
from app.iad_engine import load_iad_domain, persist_visitor_to_dynamics_crm
from app.rbac import (
    get_rbac_groups,
    invalidate_rbac_cache,
    is_admin_studio_enabled,
    list_user_assignments,
    normalize_user_id,
    resolve_user_admin_context,
    user_assignment_cfg_name,
)
from app.services.dataverse import DataverseService

dv = DataverseService()


def require_studio_admin(
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    x_admin_group: str | None = Header(default=None, alias="X-Admin-Group"),
    admin_key: str | None = Query(default=None),
) -> str:
    expected_key = os.getenv("CDS_ADMIN_KEY", "cds-operator-2026").strip()
    expected_group = os.getenv("CDS_ADMIN_GROUP", "Admin").strip()
    provided_key = (x_admin_key or admin_key or "").strip()
    provided_group = (x_admin_group or "").strip()

    if not is_admin_studio_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    if not provided_key or not secrets.compare_digest(provided_key, expected_key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    if not provided_group or not secrets.compare_digest(provided_group, expected_group):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    return provided_key


router = APIRouter(
    prefix="/v1/studio",
    tags=["Internal Admin Studio"],
    dependencies=[Depends(require_studio_admin)],
    include_in_schema=False,
)


def dv_get(path: str) -> list[dict[str, Any]]:
    resp = dv.request("GET", path, prefer_representation=False)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=f"Dataverse error on '{path}': {resp.text}")
    return resp.json().get("value", [])


class IadConfigUpsertRequest(BaseModel):
    cds_name: str
    cds_domain: str
    cds_label: str
    cds_numeric_code: int = 1
    cds_display_order: int = 10
    cds_is_active: bool = True
    payload: dict[str, Any]
    supporting_documentation: SupportingDocumentation


class IntentMapCreateRequest(BaseModel):
    name: str
    product_id: str
    industry_id: str
    persona_id: str
    problem_id: str
    tailored_value_prop: str
    buyer_role_id: Optional[str] = None
    comfort_profile_id: Optional[str] = None


class ScenarioGenerateRequest(BaseModel):
    scenario_slug: str  # "energy_utility" | "healthcare_hipaa" | "finserv_cfo" | "cleanup_all"
    visitor_email: str = "pierre@cleardatasolutionsinc.net"
    visitor_name: str = "Pierre Godard"
    visitor_company: str = "Clear Data Solutions Inc."


def get_product_valuations_map() -> tuple[float, dict[str, dict[str, Any]]]:
    pol_rows = dv_get("cds_iad_configs?$filter=cds_name eq 'asset_valuation_policy'&$select=cds_payload_json")
    default_rate = 165.0
    if pol_rows:
        try:
            default_rate = float(json.loads(pol_rows[0].get("cds_payload_json") or "{}").get("default_hourly_labor_rate_usd") or 165.0)
        except Exception:
            pass

    val_rows = dv_get("cds_iad_configs?$filter=cds_domain eq 'product_valuations'&$select=cds_payload_json")
    by_sku: dict[str, dict[str, Any]] = {}
    for r in val_rows:
        try:
            p = json.loads(r.get("cds_payload_json") or "{}")
            if p.get("sku"):
                by_sku[p["sku"]] = p
        except Exception:
            pass
    return default_rate, by_sku


@router.get("/overview")
def get_studio_overview() -> dict[str, Any]:
    """Return live Dataverse counts, product dev hours & asset valuations, intent signals, and trial ARR summary."""
    # Check if `cds_development_hours` exists on `product` before requesting it in $select
    has_dev_col = False
    try:
        chk = dv.request(
            "GET",
            "EntityDefinitions(LogicalName='product')/Attributes(LogicalName='cds_development_hours')?$select=LogicalName",
            prefer_representation=False,
        )
        has_dev_col = chk.ok
    except Exception:
        has_dev_col = False

    prod_select = "productid,productnumber,name,price,standardcost,cds_catalog_status,cds_product_version"
    if has_dev_col:
        prod_select += ",cds_development_hours"

    products = dv_get(f"products?$select={prod_select}")
    default_rate, val_by_sku = get_product_valuations_map()

    total_dev_hours = 0
    total_cap_dev_value = 0.0
    total_future_asset_value = 0.0

    for p in products:
        sku = p.get("productnumber") or ""
        v_meta = val_by_sku.get(sku, {})
        hrs = int(p.get("cds_development_hours") if p.get("cds_development_hours") is not None else (v_meta.get("development_hours") or 0))
        rate = float(v_meta.get("hourly_labor_rate_usd") or default_rate)
        cap_cost = round(hrs * rate, 2)
        annual_price = float(p.get("price") or 48000.0)
        annual_ops_cost = float(p.get("standardcost") or 0.0)
        future_val = round(cap_cost + max(0.0, (annual_price - annual_ops_cost) * 3.0), 2)

        p["development_hours"] = hrs
        p["hourly_labor_rate_usd"] = rate
        p["capitalized_dev_cost_usd"] = cap_cost
        p["true_future_asset_value_usd"] = future_val

        total_dev_hours += hrs
        total_cap_dev_value += cap_cost
        total_future_asset_value += future_val
    trials = dv_get(
        "cds_environment_provisions?$orderby=createdon desc"
        "&$select=cds_environment_provisionid,cds_name,cds_product_sku,cds_product_name,"
        "cds_visitor_name,cds_visitor_email,cds_visitor_company,cds_compute_ownership_mode,"
        "cds_client_workspace_or_sub_id,cds_trial_status,cds_trial_start_iso,cds_auto_convert_date_iso,"
        "cds_annual_contract_value_usd,cds_target_cloud_label,cds_delta_share_recipient_token"
    )
    signals = dv_get(
        "cds_intent_signals?$top=25&$orderby=createdon desc"
        "&$select=cds_intent_signalid,cds_name,cds_cta_source,cds_visitor_email,cds_visitor_company,"
        "cds_utm_source,cds_utm_campaign,cds_referral_detail,createdon"
    )
    iad_configs = dv_get(
        "cds_iad_configs?$orderby=cds_domain asc,cds_display_order asc"
        "&$select=cds_iad_configid,cds_name,cds_domain,cds_label,cds_numeric_code,cds_display_order,cds_is_active,cds_payload_json"
    )

    active_trial_acv = sum(
        int(t.get("cds_annual_contract_value_usd") or 0)
        for t in trials
        if t.get("cds_trial_status") in ("ACTIVE_TRIAL", "CONVERTED_PAID")
    )

    return {
        "metrics": {
            "total_products": len(products),
            "published_products": sum(1 for p in products if p.get("cds_catalog_status") == 715000000),
            "total_trials": len(trials),
            "active_or_paid_arr_usd": active_trial_acv,
            "recent_signals_count": len(signals),
            "iad_config_count": len(iad_configs),
            "total_development_hours": total_dev_hours,
            "default_hourly_labor_rate_usd": default_rate,
            "total_capitalized_dev_value_usd": total_cap_dev_value,
            "total_future_asset_value_usd": total_future_asset_value,
        },
        "products": products,
        "trials": trials,
        "recent_signals": signals,
        "iad_configs": iad_configs,
    }


@router.get("/discovery-taxonomy")
def get_discovery_taxonomy() -> dict[str, Any]:
    """Return Industries, Buyer Personas, Business Problems, Buyer Roles, Comfort Profiles, and Intent Maps."""
    return {
        "industries": dv_get("cds_industries?$orderby=cds_display_order asc&$select=cds_industryid,cds_name,cds_slug"),
        "personas": dv_get("cds_buyer_personas?$orderby=cds_name asc&$select=cds_buyer_personaid,cds_name,cds_slug"),
        "problems": dv_get("cds_business_problems?$orderby=cds_name asc&$select=cds_business_problemid,cds_name,cds_slug,cds_problem_summary"),
        "buyer_roles": dv_get("cds_buyer_roles?$orderby=cds_display_order asc&$select=cds_buyer_roleid,cds_name,cds_slug"),
        "comfort_profiles": dv_get("cds_comfort_profiles?$orderby=cds_display_order asc&$select=cds_comfort_profileid,cds_name,cds_slug"),
        "intent_maps": dv_get(
            "cds_product_intent_maps?$select=cds_product_intent_mapid,cds_name,cds_tailored_value_prop,"
            "_cds_product_id_value,_cds_industry_id_value,_cds_persona_id_value,_cds_problem_id_value"
        ),
    }


@router.post("/iad-config")
def upsert_iad_config(
    req: IadConfigUpsertRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Create or update any Dataverse cds_iad_configs rule with mandatory Supporting Documentation."""
    dossier = validate_and_log_change_doc(
        entity_set="cds_iad_configs",
        record_code=req.cds_name.strip(),
        record_name=req.cds_label.strip(),
        action="UPSERT_IAD_CONFIG",
        doc=req.supporting_documentation,
        actor_email=x_admin_email,
        extra_context={"domain": req.cds_domain.strip()},
    )
    esc_name = req.cds_name.strip().replace("'", "''")
    existing = dv_get(f"cds_iad_configs?$filter=cds_name eq '{esc_name}'&$select=cds_iad_configid")
    body = {
        "cds_name": req.cds_name.strip()[:100],
        "cds_domain": req.cds_domain.strip()[:80],
        "cds_label": req.cds_label.strip()[:200],
        "cds_numeric_code": req.cds_numeric_code,
        "cds_display_order": req.cds_display_order,
        "cds_is_active": bool(req.cds_is_active),
        "cds_payload_json": json.dumps(req.payload)[:100000],
    }
    if existing:
        rec_id = existing[0]["cds_iad_configid"]
        dv.request("PATCH", f"cds_iad_configs({rec_id})", json_body=body, prefer_representation=False)
        return {"updated": True, "id": rec_id, "cds_name": req.cds_name, "governance_dossier": dossier}
    resp = dv.request("POST", "cds_iad_configs", json_body=body)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return {"created": True, "id": resp.json().get("cds_iad_configid"), "cds_name": req.cds_name, "governance_dossier": dossier}


@router.post("/intent-map")
def create_product_intent_map(req: IntentMapCreateRequest) -> dict[str, Any]:
    """Bind a Published Product to an Industry + Buyer Persona + Business Problem cohort in Dataverse."""
    payload: dict[str, Any] = {
        "cds_name": req.name.strip()[:150],
        "cds_tailored_value_prop": req.tailored_value_prop.strip()[:500],
        "cds_product_id@odata.bind": f"/products({req.product_id})",
        "cds_industry_id@odata.bind": f"/cds_industries({req.industry_id})",
        "cds_persona_id@odata.bind": f"/cds_buyer_personas({req.persona_id})",
        "cds_problem_id@odata.bind": f"/cds_business_problems({req.problem_id})",
    }
    if req.buyer_role_id:
        payload["cds_buyer_role_id@odata.bind"] = f"/cds_buyer_roles({req.buyer_role_id})"
    if req.comfort_profile_id:
        payload["cds_comfort_profile_id@odata.bind"] = f"/cds_comfort_profiles({req.comfort_profile_id})"

    resp = dv.request("POST", "cds_product_intent_maps", json_body=payload)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return {"created": True, "id": resp.json().get("cds_product_intent_mapid")}


@router.post("/scenarios")
def run_contextual_test_scenario(req: ScenarioGenerateRequest) -> dict[str, Any]:
    """
    Generate rich, domain-contextual test data (with full business narrative, CRM lead,
    governed trials, and intent signals) OR wipe all test records cleanly via API.
    """
    if req.scenario_slug == "cleanup_all":
        deleted_trials = 0
        for p in dv_get("cds_environment_provisions?$filter=startswith(cds_name,'TRIAL-DEMO') or startswith(cds_name,'TRIAL-SCN')&$select=cds_environment_provisionid"):
            dv.request("DELETE", f"cds_environment_provisions({p['cds_environment_provisionid']})", prefer_representation=False)
            deleted_trials += 1
        deleted_sigs = 0
        for s in dv_get("cds_intent_signals?$filter=startswith(cds_name,'walkthrough-') or startswith(cds_name,'scn-')&$select=cds_intent_signalid"):
            dv.request("DELETE", f"cds_intent_signals({s['cds_intent_signalid']})", prefer_representation=False)
            deleted_sigs += 1
        return {
            "status": "cleaned",
            "deleted_trials": deleted_trials,
            "deleted_signals": deleted_sigs,
            "message": f"Purged {deleted_trials} test trial(s) and {deleted_sigs} test signal(s) from Dataverse.",
        }

    scenarios: dict[str, dict[str, Any]] = {
        "energy_utility": {
            "title": "Fortune 500 Grid Utility — Sub-Minute Telemetry & NERC-CIP Audit",
            "ref": "TRIAL-SCN-GRID01",
            "sku": "CDS-GRID-TELEMETRY-V1",
            "product_name": "Grid Outage & Load Telemetry Stream",
            "mode": "BYOC_DELTA_SHARE",
            "workspace": "azure:eastus2:unity-metastore-grid-prod",
            "written_auth": False,
            "acv": 54000,
            "cloud": "Microsoft Azure (Databricks / Fabric)",
            "utm_source": "azure_cosell",
            "utm_campaign": "grid_telemetry_q4",
            "narrative": "VP Grid Operations evaluating 4.2M-row SCADA feed with SHA-256 meter ID masking and 3.6x ROI.",
        },
        "enterprise_ai": {
            "title": "Multi-Cloud Enterprise AI Gateway & Zero-PII RAG",
            "ref": "TRIAL-SCN-AI02",
            "sku": "CDS-AI-GATEWAY-PACK-V1",
            "product_name": "GovernanceFirst™ Enterprise AI & RAG Accelerator",
            "mode": "BYOC_DELTA_SHARE",
            "workspace": "aws:us-east-1:bedrock-unity-ai-gateway",
            "written_auth": False,
            "acv": 48000,
            "cloud": "Amazon Web Services (AWS Bedrock / Databricks)",
            "utm_source": "databricks_partner",
            "utm_campaign": "enterprise_ai_14day",
            "narrative": "CISO & VP Data evaluating multi-model routing (Foundry/Bedrock/Vertex) with hard token FinOps caps.",
        },
        "cfo_azure_dw": {
            "title": "CFO / Budget Director — Legacy Oracle/SQL Modernization to Azure Fabric",
            "ref": "TRIAL-SCN-AZ03",
            "sku": "CDS-AZ-FABRIC-DW-V1",
            "product_name": "Azure Enterprise DW (Microsoft Fabric / Synapse / SQL Server)",
            "mode": "CLIENT_SUBSCRIPTION_MANAGED",
            "workspace": "sub:8f3a91c2-4410-4b9e-91a4-b2c100009903",
            "written_auth": True,
            "acv": 48000,
            "cloud": "Microsoft Azure (Fabric / Synapse / Purview)",
            "utm_source": "linkedin",
            "utm_campaign": "cfo_finops_modernization",
            "narrative": "Budget Director migrating 3 legacy SQL/Oracle warehouses with written subscription auth & hard spend caps.",
        },
    }

    scn = scenarios.get(req.scenario_slug)
    if not scn:
        raise HTTPException(status_code=400, detail=f"Unknown scenario_slug: {req.scenario_slug}")

    now_utc = datetime.now(timezone.utc)
    start_iso = now_utc.strftime("%Y-%m-%d")
    convert_iso = (now_utc + timedelta(days=14)).strftime("%Y-%m-%d")

    crm_res = persist_visitor_to_dynamics_crm(
        full_name=req.visitor_name,
        email=req.visitor_email,
        company=req.visitor_company,
        job_title="VP Data & Analytics / Architect",
        cta_source=f"Studio Scenario: {scn['title']}",
        interest_notes=scn["narrative"],
        utm_source=scn["utm_source"],
        utm_medium="admin_studio",
        utm_campaign=scn["utm_campaign"],
    )

    prov_body = {
        "cds_name": scn["ref"],
        "cds_product_sku": scn["sku"],
        "cds_product_name": scn["product_name"],
        "cds_visitor_name": req.visitor_name,
        "cds_visitor_email": req.visitor_email.strip().lower(),
        "cds_visitor_company": req.visitor_company,
        "cds_compute_ownership_mode": scn["mode"],
        "cds_client_workspace_or_sub_id": scn["workspace"],
        "cds_written_auth_granted": scn["written_auth"],
        "cds_auto_convert_accepted": True,
        "cds_trial_status": "ACTIVE_TRIAL",
        "cds_trial_start_iso": start_iso,
        "cds_auto_convert_date_iso": convert_iso,
        "cds_annual_contract_value_usd": scn["acv"],
        "cds_scale_factor": "1.5x",
        "cds_target_cloud_label": scn["cloud"],
        "cds_delta_share_recipient_token": f"iad-share://{scn['sku'].lower()}/{scn['ref'].lower()}-token",
        "cds_crm_lead_id": crm_res.get("lead_id") or "",
    }
    existing_p = dv_get(f"cds_environment_provisions?$filter=cds_name eq '{scn['ref']}'&$select=cds_environment_provisionid")
    if existing_p:
        dv.request("PATCH", f"cds_environment_provisions({existing_p[0]['cds_environment_provisionid']})", json_body=prov_body, prefer_representation=False)
    else:
        dv.request("POST", "cds_environment_provisions", json_body=prov_body, prefer_representation=False)

    sig_name = f"scn-{req.scenario_slug[:18]}"
    sig_body = {
        "cds_name": sig_name,
        "cds_signal_type": 715000001,
        "cds_session_hash": f"studio_{req.scenario_slug}"[:32],
        "cds_cta_source": f"Studio Scenario: {scn['ref']}",
        "cds_visitor_email": req.visitor_email.strip().lower(),
        "cds_visitor_company": req.visitor_company,
        "cds_utm_source": scn["utm_source"],
        "cds_utm_medium": "admin_studio",
        "cds_utm_campaign": scn["utm_campaign"],
        "cds_referral_detail": scn["narrative"][:300],
    }
    existing_s = dv_get(f"cds_intent_signals?$filter=cds_name eq '{sig_name}'&$select=cds_intent_signalid")
    if existing_s:
        dv.request("PATCH", f"cds_intent_signals({existing_s[0]['cds_intent_signalid']})", json_body=sig_body, prefer_representation=False)
    else:
        dv.request("POST", "cds_intent_signals", json_body=sig_body, prefer_representation=False)

    return {
        "status": "seeded",
        "scenario": scn,
        "crm_status": crm_res.get("crm_status"),
        "message": f"Provisioned scenario '{scn['title']}' ({scn['ref']}) for {req.visitor_email}.",
    }


class UserGroupAssignmentRequest(BaseModel):
    user_id: str
    group_id: str


@router.get("/rbac")
def list_studio_rbac_groups(
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Return TBL(UserID, UserGroup) assignments, RBAC Group definitions, and the caller's resolved role tier."""
    caller_ctx = resolve_user_admin_context(x_admin_email or "pierre@cleardatasolutionsinc.net")
    return {
        "caller": caller_ctx,
        "groups": get_rbac_groups(),
        "assignments": list_user_assignments(),
    }


@router.post("/rbac/assign")
def assign_user_to_rbac_group(
    req: UserGroupAssignmentRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Upsert a TBL(UserID, UserGroup) mapping in Dataverse (Platform Admin / Super Admin only)."""
    caller = resolve_user_admin_context(x_admin_email or "")
    if caller.get("level", 0) < 80:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Platform Admin or Super Admin can assign RBAC roles.")

    uid = normalize_user_id(req.user_id)
    gid = req.group_id.strip()
    valid_groups = {g["slug"] for g in get_rbac_groups()}
    if not uid or "@" not in uid:
        raise HTTPException(status_code=400, detail="Valid UserID (work email) is required.")
    if gid not in valid_groups:
        raise HTTPException(status_code=400, detail=f"Invalid group_id '{gid}'. Valid: {sorted(valid_groups)}")

    cfg_name = user_assignment_cfg_name(uid)
    existing = dv_get(
        f"cds_iad_configs?$filter=cds_domain eq 'admin_user_assignments' and cds_name eq '{cfg_name}'&$select=cds_iad_configid"
    )
    body = {
        "cds_name": cfg_name[:100],
        "cds_domain": "admin_user_assignments",
        "cds_label": uid[:200],
        "cds_numeric_code": 1,
        "cds_display_order": 10,
        "cds_is_active": True,
        "cds_payload_json": json.dumps({"user_id": uid, "group_id": gid}),
    }
    if existing:
        dv.request("PATCH", f"cds_iad_configs({existing[0]['cds_iad_configid']})", json_body=body, prefer_representation=False)
    else:
        resp = dv.request("POST", "cds_iad_configs", json_body=body)
        if not resp.ok:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)

    invalidate_rbac_cache()
    return {"assigned": True, "user_id": uid, "group_id": gid}


@router.delete("/rbac/assign")
def remove_user_rbac_assignment(
    user_id: str = Query(...),
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Remove a custom TBL(UserID, UserGroup) assignment from Dataverse."""
    caller = resolve_user_admin_context(x_admin_email or "")
    if caller.get("level", 0) < 80:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Platform Admin or Super Admin can modify RBAC roles.")

    uid = normalize_user_id(user_id)
    cfg_name = user_assignment_cfg_name(uid)
    existing = dv_get(
        f"cds_iad_configs?$filter=cds_domain eq 'admin_user_assignments' and cds_name eq '{cfg_name}'&$select=cds_iad_configid"
    )
    for row in existing:
        dv.request("DELETE", f"cds_iad_configs({row['cds_iad_configid']})", prefer_representation=False)
    invalidate_rbac_cache()
    return {"removed": True, "user_id": uid}


class ProductValuationUpdateRequest(BaseModel):
    sku: str
    development_hours: int
    hourly_labor_rate_usd: float = 165.0
    supporting_documentation: SupportingDocumentation


@router.post("/products/valuation")
def update_product_development_hours(
    req: ProductValuationUpdateRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """
    Record `development_hours` and `hourly_labor_rate_usd` on a Product SKU (`products.cds_development_hours`
    + Dataverse valuation registry), compute `HRS * Labor Cost` & True Future Asset Value, and log
    GovernanceFirst™ Supporting Documentation.
    """
    clean_sku = req.sku.strip()
    esc_sku = clean_sku.replace("'", "''")
    prods = dv_get(f"products?$filter=productnumber eq '{esc_sku}'&$select=productid,productnumber,name,price,standardcost")
    if not prods:
        raise HTTPException(status_code=404, detail=f"Product SKU '{clean_sku}' not found.")
    prod = prods[0]
    pid = prod["productid"]

    hrs = max(0, int(req.development_hours))
    rate = max(0.0, float(req.hourly_labor_rate_usd))
    cap_dev_cost = round(hrs * rate, 2)
    annual_price = float(prod.get("price") or 48000.0)
    annual_ops_cost = float(prod.get("standardcost") or 0.0)
    true_future_value = round(cap_dev_cost + max(0.0, (annual_price - annual_ops_cost) * 3.0), 2)

    dossier = validate_and_log_change_doc(
        entity_set="products",
        record_code=clean_sku,
        record_name=prod.get("name") or clean_sku,
        action="UPDATE_PRODUCT_DEV_HOURS_VALUATION",
        doc=req.supporting_documentation,
        actor_email=x_admin_email,
        extra_context={
            "development_hours": hrs,
            "hourly_labor_rate_usd": rate,
            "capitalized_dev_cost_usd": cap_dev_cost,
            "true_future_asset_value_usd": true_future_value,
        },
    )

    try:
        dv.request(
            "PATCH",
            f"products({pid})",
            json_body={"cds_development_hours": hrs},
            prefer_representation=False,
        )
    except Exception:
        pass

    val_slug = clean_sku.lower().replace("-", "_")[:70]
    cfg_name = f"prod_val_{val_slug}"[:100]
    existing = dv_get(f"cds_iad_configs?$filter=cds_name eq '{cfg_name}'&$select=cds_iad_configid")
    cfg_body = {
        "cds_name": cfg_name,
        "cds_domain": "product_valuations",
        "cds_label": f"{prod.get('name', clean_sku)} ({clean_sku}) — {hrs} hrs @ ${rate:.0f}/hr"[:200],
        "cds_numeric_code": 1,
        "cds_display_order": 1,
        "cds_is_active": True,
        "cds_payload_json": json.dumps(
            {
                "sku": clean_sku,
                "product_id": pid,
                "development_hours": hrs,
                "hourly_labor_rate_usd": rate,
                "capitalized_dev_cost_usd": cap_dev_cost,
                "true_future_asset_value_usd": true_future_value,
            }
        ),
    }
    if existing:
        dv.request("PATCH", f"cds_iad_configs({existing[0]['cds_iad_configid']})", json_body=cfg_body, prefer_representation=False)
    else:
        dv.request("POST", "cds_iad_configs", json_body=cfg_body, prefer_representation=False)

    return {
        "updated": True,
        "sku": clean_sku,
        "development_hours": hrs,
        "hourly_labor_rate_usd": rate,
        "capitalized_dev_cost_usd": cap_dev_cost,
        "true_future_asset_value_usd": true_future_value,
        "governance_dossier": dossier,
    }
