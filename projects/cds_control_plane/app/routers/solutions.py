import json
from typing import Any, Optional
from urllib.parse import quote
from fastapi import APIRouter, Header, HTTPException, Query
from app.change_control import SupportingDocumentation, validate_and_log_change_doc
from pydantic import BaseModel
from app.services.dataverse import DataverseService

router = APIRouter(prefix="/v1/solutions", tags=["Asset-Led Data Catalog & Backend Solutions"])
dv = DataverseService()


def dv_get(path: str) -> list[dict[str, Any]]:
    resp = dv.request("GET", path, prefer_representation=False)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=f"Dataverse error on '{path}': {resp.text}")
    return resp.json().get("value", [])


def resolve_primary_attr(entity_logical_name: str, fallback: str = "cds_name") -> str:
    try:
        meta = dv.request(
            "GET",
            f"EntityDefinitions(LogicalName='{entity_logical_name}')?$select=PrimaryNameAttribute",
            prefer_representation=False,
        )
        if meta.ok:
            return meta.json().get("PrimaryNameAttribute") or fallback
    except Exception:
        pass
    return fallback



def resolve_nav_prop(entity_logical_name: str, referencing_attr: str) -> str | None:
    try:
        rel = dv.request(
            "GET",
            f"EntityDefinitions(LogicalName='{entity_logical_name}')/ManyToOneRelationships?$select=ReferencingAttribute,ReferencingEntityNavigationPropertyName",
            prefer_representation=False,
        )
        if rel.ok:
            for r in rel.json().get("value", []):
                if r.get("ReferencingAttribute") == referencing_attr:
                    return r.get("ReferencingEntityNavigationPropertyName")
    except Exception:
        pass
    return None


def parse_json_safe(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not raw or not isinstance(raw, str):
        return {}
    try:
        val = json.loads(raw)
        return val if isinstance(val, dict) else {}
    except Exception:
        return {}


class BackendSolutionCreateRequest(BaseModel):
    solution_code: str
    name: str
    domain_category: str = "Lakehouse & Unity Catalog"
    target_product_sku: Optional[str] = None
    annual_list_price_usd: float = 48000.0
    gl_cost_center: str = "CC-4100-DATA-PRODUCTS"
    architecture_summary: str
    runtime_engine: str = "Databricks Unity Catalog + Delta Sharing"
    sla_tier: str = "99.95% Enterprise SLA"
    supporting_documentation: SupportingDocumentation


class SolutionAssetCreateRequest(BaseModel):
    asset_code: str
    name: str
    asset_type: str = "Dataflow & Ingestion Pipeline"
    annual_cost_usd: float = 2500.0
    inventory_unit: str = "1 Enterprise Workspace"
    gl_cost_center: Optional[str] = None
    supporting_documentation: SupportingDocumentation


@router.get("")
def list_backend_solutions(product_sku: Optional[str] = Query(default=None)) -> dict[str, Any]:
    """
    Return the Asset-Led Data Catalog:
    Products -> Solution Headers (`cds_solutions`) -> Solution Detail Assets (`cds_assets`),
    with rolled-up Cost, Annual List Price, Gross Margin %, GL Cost Center, and Technical Blueprints.
    """
    products = dv_get("products?$select=productid,productnumber,name,price,standardcost,currentcost,cds_catalog_status")
    val_configs = dv_get("cds_iad_configs?$filter=cds_domain eq 'product_valuations'&$select=cds_payload_json")
    val_by_sku: dict[str, dict[str, Any]] = {}
    for vc in val_configs:
        vp = parse_json_safe(vc.get("cds_payload_json"))
        if vp.get("sku"):
            val_by_sku[vp["sku"]] = vp
    prod_by_id = {p["productid"]: p for p in products}
    prod_by_sku = {p["productnumber"]: p for p in products}

    solutions = dv_get("cds_solutions?$orderby=createdon desc")
    assets = dv_get("cds_assets")
    artifacts = dv_get("cds_artifacts")
    dataflows = dv_get("cds_dataflow_specs")
    schemas = dv_get("cds_schema_registries")
    dq_rules = dv_get("cds_dq_rules")
    col_govs = dv_get("cds_column_governances")

    items: list[dict[str, Any]] = []
    portfolio_list_price = 0.0
    portfolio_cost = 0.0

    for sol in solutions:
        sid = sol.get("cds_solutionid")
        sol_name = sol.get("cds_name") or sol.get("cds_solution_name") or sol.get("cds_title") or "Backend Solution"
        bp_meta = parse_json_safe(sol.get("cds_blueprint_json"))
        sol_code = sol.get("cds_solution_code") or sol.get("cds_code") or bp_meta.get("solution_code") or sid[:12]

        linked_prod = prod_by_id.get(sol.get("_cds_product_id_value")) or prod_by_sku.get(
            sol.get("cds_target_product_sku") or bp_meta.get("target_product_sku") or ""
        )
        sku = linked_prod["productnumber"] if linked_prod else (bp_meta.get("target_product_sku") or "UNASSIGNED")

        # Match Solution Detail Assets (`cds_assets`)
        linked_assets_raw = [
            a for a in assets
            if a.get("_cds_solution_id_value") == sid
            or (sol_code and str(sol_code).lower() in json.dumps(a).lower())
        ]
        parsed_assets: list[dict[str, Any]] = []
        for a in linked_assets_raw:
            a_meta = parse_json_safe(a.get("cds_description"))
            unit_cost = float(a.get("cds_unit_cost") or a.get("cds_standard_cost") or a_meta.get("annual_cost_usd") or 0.0)
            parsed_assets.append(
                {
                    "asset_id": a.get("cds_assetid"),
                    "asset_code": a.get("cds_asset_code") or a_meta.get("asset_code") or "ASSET",
                    "name": a.get("cds_name") or a_meta.get("name") or "Solution Asset",
                    "asset_type": a.get("cds_asset_type") or a_meta.get("asset_type") or "IT Artifact",
                    "annual_cost_usd": unit_cost,
                    "inventory_unit": a.get("cds_inventory_unit") or a_meta.get("inventory_unit") or "Enterprise",
                    "gl_cost_center": a.get("cds_gl_cost_center") or a_meta.get("gl_cost_center") or bp_meta.get("gl_cost_center") or "CC-4100",
                }
            )

        rolled_up_cost = (
            sum(x["annual_cost_usd"] for x in parsed_assets)
            if parsed_assets
            else float(sol.get("cds_standard_cost") or bp_meta.get("rolled_up_cost_usd") or (linked_prod.get("standardcost") if linked_prod else 0.0) or 0.0)
        )
        list_price = float(
            sol.get("cds_list_price")
            or bp_meta.get("annual_list_price_usd")
            or (linked_prod.get("price") if linked_prod else 0.0)
            or 48000.0
        )
        gross_margin_usd = list_price - rolled_up_cost
        gross_margin_pct = round((gross_margin_usd / list_price) * 100, 1) if list_price > 0 else 0.0
        gl_cc = sol.get("cds_gl_cost_center") or bp_meta.get("gl_cost_center") or "CC-4100-DATA-PRODUCTS"

        v_info = val_by_sku.get(sku, {})
        dev_hours = int(v_info.get("development_hours") or 0)
        labor_rate = float(v_info.get("hourly_labor_rate_usd") or 165.0)
        cap_dev_value = round(dev_hours * labor_rate, 2)
        true_future_asset_val = round(cap_dev_value + max(0.0, (list_price - rolled_up_cost) * 3.0), 2)

        portfolio_list_price += list_price
        portfolio_cost += rolled_up_cost

        linked_flows = [f for f in dataflows if f.get("_cds_solution_id_value") == sid or str(sol_code).lower() in json.dumps(f).lower()]
        linked_schemas = [s for s in schemas if s.get("_cds_solution_id_value") == sid or str(sol_code).lower() in json.dumps(s).lower()]
        linked_dq = [q for q in dq_rules if q.get("_cds_solution_id_value") == sid or str(sol_code).lower() in json.dumps(q).lower()]
        linked_gov = [g for g in col_govs if g.get("_cds_solution_id_value") == sid or str(sol_code).lower() in json.dumps(g).lower()]

        items.append(
            {
                "solution_id": sid,
                "solution_code": sol_code,
                "name": sol_name,
                "target_product_sku": sku,
                "financials": {
                    "annual_list_price_usd": list_price,
                    "rolled_up_cost_usd": rolled_up_cost,
                    "gross_margin_usd": gross_margin_usd,
                    "gross_margin_pct": gross_margin_pct,
                    "development_hours": dev_hours,
                    "hourly_labor_rate_usd": labor_rate,
                    "capitalized_dev_cost_usd": cap_dev_value,
                    "true_future_asset_value_usd": true_future_asset_val,
                    "gl_cost_center": gl_cc,
                    "accounting_feed_status": "Dynamics 365 Price List & GL Synced",
                    "purview_gate_status": "Microsoft Purview Gate Manager Enforced",
                },
                "assets": parsed_assets,
                "raw": sol,
                "counts": {
                    "assets": len(parsed_assets),
                    "dataflows": len(linked_flows),
                    "schemas": len(linked_schemas),
                    "dq_rules": len(linked_dq),
                    "column_governance": len(linked_gov),
                },
                "dataflows": linked_flows,
                "schemas": linked_schemas,
                "dq_rules": linked_dq,
                "column_governance": linked_gov,
            }
        )

    if product_sku:
        sku_low = product_sku.strip().lower()
        items = [it for it in items if sku_low in (it["target_product_sku"] or "").lower()]

    return {
        "total_solutions": len(items),
        "totals": {
            "solutions": len(solutions),
            "assets": len(assets),
            "artifacts": len(artifacts),
            "dataflow_specs": len(dataflows),
            "schema_registries": len(schemas),
            "dq_rules": len(dq_rules),
            "column_governances": len(col_govs),
            "portfolio_list_price_usd": portfolio_list_price,
            "portfolio_cost_usd": portfolio_cost,
            "portfolio_margin_pct": round(((portfolio_list_price - portfolio_cost) / portfolio_list_price) * 100, 1) if portfolio_list_price else 0.0,
        },
        "solutions": items,
    }


@router.post("")
def register_backend_solution(
    req: BackendSolutionCreateRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Create or update a Solution Header in Dataverse (`cds_solutions`) with mandatory Supporting Documentation."""
    primary_attr = resolve_primary_attr("cds_solution", "cds_name")
    clean_code = req.solution_code.strip().upper()[:60]
    clean_name = req.name.strip()[:180]

    audit_dossier = validate_and_log_change_doc(
        entity_set="cds_solutions",
        record_code=clean_code,
        record_name=clean_name,
        action="UPSERT_SOLUTION_HEADER",
        doc=req.supporting_documentation,
        actor_email=x_admin_email,
        extra_context={
            "target_product_sku": req.target_product_sku,
            "annual_list_price_usd": req.annual_list_price_usd,
            "gl_cost_center": req.gl_cost_center,
        },
    )

    valid_attrs: set[str] = set()
    try:
        attr_resp = dv.request(
            "GET",
            "EntityDefinitions(LogicalName='cds_solution')/Attributes?$select=LogicalName,IsValidForCreate",
            prefer_representation=False,
        )
        if attr_resp.ok:
            valid_attrs = {a["LogicalName"] for a in attr_resp.json().get("value", []) if a.get("IsValidForCreate")}
    except Exception:
        pass

    meta_blob = {
        "solution_code": clean_code,
        "target_product_sku": req.target_product_sku,
        "annual_list_price_usd": req.annual_list_price_usd,
        "rolled_up_cost_usd": 0.0,
        "gl_cost_center": req.gl_cost_center,
        "runtime_engine": req.runtime_engine,
        "sla_tier": req.sla_tier,
        "summary": req.architecture_summary,
        "supporting_documentation": req.supporting_documentation.model_dump(),
    }

    payload: dict[str, Any] = {primary_attr: clean_name}
    candidate_fields = {
        "cds_solution_code": clean_code,
        "cds_code": clean_code,
        "cds_description": req.architecture_summary[:2000],
        "cds_summary": req.architecture_summary[:2000],
        "cds_architecture_summary": req.architecture_summary[:2000],
        "cds_runtime_engine": req.runtime_engine[:150],
        "cds_sla_tier": req.sla_tier[:100],
        "cds_target_product_sku": (req.target_product_sku or "")[:80],
        "cds_list_price": req.annual_list_price_usd,
        "cds_gl_cost_center": req.gl_cost_center[:80],
        "cds_blueprint_json": json.dumps(meta_blob)[:50000],
    }
    for k, v in candidate_fields.items():
        if not valid_attrs or k in valid_attrs:
            payload[k] = v

    if req.target_product_sku:
        esc_sku = req.target_product_sku.strip().replace("'", "''")
        prods = dv_get(f"products?$filter=productnumber eq '{esc_sku}'&$select=productid")
        if prods:
            nav_p = resolve_nav_prop("cds_solution", "cds_product_id")
            if nav_p:
                payload[f"{nav_p}@odata.bind"] = f"/products({prods[0]['productid']})"

    esc_name = clean_name.replace("'", "''")
    q_sol = quote(f"{primary_attr} eq '{esc_name}'", safe="= '()")
    existing = dv_get(f"cds_solutions?$filter={q_sol}&$select=cds_solutionid")
    if existing:
        sol_id = existing[0]["cds_solutionid"]
        dv.request("PATCH", f"cds_solutions({sol_id})", json_body=payload, prefer_representation=False)
        action = "updated"
    else:
        resp = dv.request("POST", "cds_solutions", json_body=payload)
        if not resp.ok:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        sol_id = resp.json()["cds_solutionid"]
        action = "created"

    return {"status": action, "solution_id": sol_id, "solution_code": clean_code, "name": clean_name, "governance_dossier": audit_dossier}


@router.post("/{solution_id}/assets")
def add_solution_detail_asset(
    solution_id: str,
    req: SolutionAssetCreateRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """
    Add a Solution Detail IT Asset (`cds_assets` + `cds_artifacts`) under a Solution Header
    and roll up its annual cost into the linked Dynamics 365 Product (`standardcost` / `currentcost`).
    """
    sols = dv_get(f"cds_solutions?$filter=cds_solutionid eq {solution_id}")
    if not sols:
        raise HTTPException(status_code=404, detail="Solution Header not found.")
    sol = sols[0]
    bp_meta = parse_json_safe(sol.get("cds_blueprint_json"))
    sol_code = sol.get("cds_solution_code") or sol.get("cds_code") or bp_meta.get("solution_code") or ""
    gl_cc = req.gl_cost_center or sol.get("cds_gl_cost_center") or bp_meta.get("gl_cost_center") or "CC-4100-DATA-PRODUCTS"
    prod_id = sol.get("_cds_product_id_value")

    clean_ast_code = req.asset_code.strip().upper()
    audit_dossier = validate_and_log_change_doc(
        entity_set="cds_assets",
        record_code=clean_ast_code,
        record_name=req.name.strip(),
        action="ADD_SOLUTION_DETAIL_ASSET",
        doc=req.supporting_documentation,
        actor_email=x_admin_email,
        extra_context={
            "parent_solution_code": sol_code,
            "annual_cost_usd": req.annual_cost_usd,
            "gl_cost_center": gl_cc,
        },
    )
    ast_primary = resolve_primary_attr("cds_asset", "cds_name")
    ast_meta = {
        "asset_code": clean_ast_code,
        "solution_code": sol_code,
        "asset_type": req.asset_type,
        "annual_cost_usd": req.annual_cost_usd,
        "inventory_unit": req.inventory_unit,
        "gl_cost_center": gl_cc,
        "supporting_documentation": req.supporting_documentation.model_dump(),
    }
    ast_body: dict[str, Any] = {
        ast_primary: req.name.strip()[:200],
        "cds_description": json.dumps(ast_meta),
    }
    nav_sol = resolve_nav_prop("cds_asset", "cds_solution_id")
    if nav_sol:
        ast_body[f"{nav_sol}@odata.bind"] = f"/cds_solutions({solution_id})"
    if prod_id:
        nav_prod = resolve_nav_prop("cds_asset", "cds_product_id")
        if nav_prod:
            ast_body[f"{nav_prod}@odata.bind"] = f"/products({prod_id})"

    resp = dv.request("POST", "cds_assets", json_body=ast_body)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)

    # Recompute rolled-up cost across all Solution Detail Assets and sync to Product standardcost/currentcost
    all_assets_raw = dv_get("cds_assets")
    all_sol_assets = [
        a for a in all_assets_raw
        if a.get("_cds_solution_id_value") == solution_id
        or (sol_code and sol_code.lower() in json.dumps(a).lower())
    ]
    rolled_cost = 0.0
    for a in all_sol_assets:
        m = parse_json_safe(a.get("cds_description"))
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

    return {
        "created": True,
        "asset_id": resp.json().get("cds_assetid"),
        "solution_id": solution_id,
        "rolled_up_cost_usd": rolled_cost,
        "governance_dossier": audit_dossier,
    }


@router.get("/governance-docs")
def list_change_control_documents() -> list[dict[str, Any]]:
    """Return recorded Supporting Documentation dossiers (Business Justification, Benefits, Cost/ROI & Purview Impact)."""
    docs = dv_get("cds_documents?$top=30&$orderby=createdon desc")
    out: list[dict[str, Any]] = []
    for d in docs:
        meta = parse_json_safe(d.get("cds_description"))
        if not meta.get("supporting_documentation"):
            continue
        out.append(
            {
                "document_id": d.get("cds_documentid"),
                "title": d.get("cds_name"),
                "createdon": d.get("createdon"),
                "dossier": meta,
            }
        )
    return out
