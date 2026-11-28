import hashlib
import json
import re
from typing import Any, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from app.iad_engine import get_iad_singleton, load_iad_domain, persist_visitor_to_dynamics_crm
from app.rbac import resolve_user_admin_context
from app.notifications import send_cds_notification
from app.models import CatalogStatus
from app.services.dataverse import DataverseService

router = APIRouter(prefix="/v1/discover", tags=["Intent Discovery"])
dv = DataverseService()

TOKEN_PATTERN = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")

CATEGORY_LABELS = {
    715000000: "Data Governance & Trust",
    715000001: "CBA & Value Realization (ROI)",
    715000002: "Licensing Terms & Cost Control",
    715000003: "Project Planning & Execution",
}


def dv_get(path: str) -> list[dict]:
    resp = dv.request("GET", path, prefer_representation=False)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=f"Dataverse error on '{path}': {resp.text}")
    return resp.json().get("value", [])


def render_tokens(text: str | None, variables: dict[str, str]) -> str:
    if not text:
        return ""
    return TOKEN_PATTERN.sub(lambda m: variables.get(m.group(1), m.group(0)), text)


def parse_json_safe(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        val = json.loads(raw)
        return val if isinstance(val, dict) else {}
    except Exception:
        return {}


class SignalRequest(BaseModel):
    session_id: str
    signal_type: int = 715000001
    industry_id: Optional[str] = None
    persona_id: Optional[str] = None
    problem_id: Optional[str] = None
    buyer_role_id: Optional[str] = None
    comfort_profile_id: Optional[str] = None
    product_id: Optional[str] = None
    referral_source: Optional[int] = None
    referral_detail: Optional[str] = None
    referrer_url: Optional[str] = None
    utm_source: Optional[str] = None
    utm_medium: Optional[str] = None
    utm_campaign: Optional[str] = None
    target_cloud: Optional[int] = None
    cloud_region_or_notes: Optional[str] = None
    cta_source: Optional[str] = None
    visitor_email: Optional[str] = None
    visitor_company: Optional[str] = None
    crm_lead_id: Optional[str] = None


class CtaGateRegistrationRequest(BaseModel):
    session_id: str
    full_name: str
    email: str
    company: str
    job_title: Optional[str] = None
    phone: Optional[str] = None
    cta_source: str = "Continue Button"
    interest_notes: Optional[str] = None
    referral_source: Optional[int] = None
    referrer_url: Optional[str] = None
    utm_source: Optional[str] = None
    utm_medium: Optional[str] = None
    utm_campaign: Optional[str] = None


class ReleaseAlertRequest(BaseModel):
    session_id: str
    email: str
    full_name: Optional[str] = None
    company: Optional[str] = None
    alert_topic: str = "All Platform & Data Product Releases"
    referrer_url: Optional[str] = None
    utm_source: Optional[str] = None
    utm_medium: Optional[str] = None
    utm_campaign: Optional[str] = None


@router.get("/attribution-sources")
def list_attribution_sources() -> list[dict]:
    """Infrastructure-as-Data (IaD): Loaded dynamically from Dataverse cds_iad_configs."""
    return load_iad_domain("referral_sources")


@router.get("/cloud-targets")
def list_cloud_targets() -> list[dict]:
    """Infrastructure-as-Data (IaD): Loaded dynamically from Dataverse cds_iad_configs."""
    return load_iad_domain("cloud_targets")


@router.get("/release-topics")
def list_release_topics() -> list[dict]:
    """Infrastructure-as-Data (I-A-D): Release & Newsletter alert topics from Dataverse."""
    items = load_iad_domain("release_topics")
    if items:
        return items
    return [
        {"slug": "all-releases", "label": "All Platform & Data Product Releases"},
        {"slug": "newsletter", "label": "Newsletter"},
        {"slug": "data-products", "label": "Data Products & GovernanceFirst Packs"},
        {"slug": "enterprise-ai", "label": "Enterprise AI & Multi-Cloud Gateways"},
        {"slug": "partner-updates", "label": "Partner Co-Sell Program Updates"},
    ]


@router.get("/iad-policy")
def get_iad_storefront_policy() -> dict[str, Any]:
    """Return IaD-driven CTA gate rules and Public Release Construction banner settings."""
    cta_policy = get_iad_singleton(
        "cta_gate_policy",
        {
            "enabled": True,
            "require_for_continue": True,
            "require_for_all_ctas": True,
            "modal_eyebrow": "ClearDataSolutionsInc.net • Executive Access & Intent Verification",
            "modal_title": "Verify Your Work Profile to Continue",
            "modal_subtitle": (
                "Unlock interactive CBA/ROI models, licensing caps, 30-60-90 day rollout blueprints, "
                "and sandbox specifications—persisted directly to your Dynamics 365 advisory profile."
            ),
        },
    )
    release_banner = get_iad_singleton(
        "public_release_banner",
        {
            "enabled": True,
            "status_badge": "Public Release • Continuous Updates in Progress",
            "headline": "Site Under Active Continuous Enhancement — Check Back Regularly for Latest Releases",
            "message": (
                "ClearDataSolutionsInc.net is live in public release with continuous weekly rollouts across "
                "GovernanceFirst™ data products, multi-cloud AI gateways, and sandbox automation. "
                "Prefer automatic notifications? Leave your email to receive instant release alerts."
            ),
        },
    )
    return {"cta_gate": cta_policy, "release_banner": release_banner, "release_topics": list_release_topics()}


@router.post("/cta-capture")
def capture_cta_intent_and_crm_lead(req: CtaGateRegistrationRequest) -> dict[str, Any]:
    """Persist high-intent CTA click / Continue registration into Dynamics 365 CRM + cds_intent_signals."""
    crm_res = persist_visitor_to_dynamics_crm(
        full_name=req.full_name,
        email=req.email,
        company=req.company,
        job_title=req.job_title,
        phone=req.phone,
        cta_source=req.cta_source,
        interest_notes=req.interest_notes,
        utm_source=req.utm_source,
        utm_medium=req.utm_medium,
        utm_campaign=req.utm_campaign,
        referrer_url=req.referrer_url,
    )

    session_hash = hashlib.sha256(req.session_id.encode("utf-8")).hexdigest()[:32]
    sig_payload: dict[str, Any] = {
        "cds_name": f"cta-{session_hash[:10]}",
        "cds_signal_type": 715000001,
        "cds_session_hash": session_hash,
        "cds_cta_source": req.cta_source[:150],
        "cds_visitor_email": req.email.strip().lower()[:200],
        "cds_visitor_company": req.company.strip()[:200],
        "cds_referral_detail": f"{req.full_name} ({req.job_title or 'Prospect'}) | {req.interest_notes or req.cta_source}"[:300],
    }
    if crm_res.get("lead_id"):
        sig_payload["cds_crm_lead_id"] = crm_res["lead_id"]
    if req.referral_source is not None:
        sig_payload["cds_referral_source"] = req.referral_source
    if req.referrer_url:
        sig_payload["cds_referrer_url"] = req.referrer_url[:500]
    if req.utm_source:
        sig_payload["cds_utm_source"] = req.utm_source[:120]
    if req.utm_medium:
        sig_payload["cds_utm_medium"] = req.utm_medium[:120]
    if req.utm_campaign:
        sig_payload["cds_utm_campaign"] = req.utm_campaign[:150]

    dv.request("POST", "cds_intent_signals", json_body=sig_payload, prefer_representation=False)

    notif_res = send_cds_notification(
        event_type="CTA_VISITOR_VERIFIED",
        recipient_email=req.email,
        recipient_name=req.full_name,
        company=req.company,
        reference_id=crm_res["visitor_token"],
        subject="Welcome to ClearDataSolutionsInc.net — Executive Evaluation Access Unlocked",
        body_text=(
            f"Hello {req.full_name},\n\n"
            f"Thank you for verifying your profile ({req.company}) on ClearDataSolutionsInc.net.\n"
            f"Selected Action: {req.cta_source}\n\n"
            f"You now have full access to interactive CBA/ROI models, GovernanceFirst™ licensing guardrails, "
            f"30-60-90 day rollout blueprints, and I-A-D trial provisioning.\n\n"
            f"— Clear Data Solutions Inc."
        ),
        cc_operator=True,
    )

    admin_ctx = resolve_user_admin_context(req.email)
    return {
        "registered": True,
        "notification": notif_res,
        "visitor_token": crm_res["visitor_token"],
        "crm_status": crm_res["crm_status"],
        "lead_id": crm_res.get("lead_id"),
        "contact_id": crm_res.get("contact_id"),
        "admin_context": admin_ctx,
        "profile": {
            "full_name": req.full_name,
            "email": req.email.strip().lower(),
            "company": req.company,
            "job_title": req.job_title or "",
        },
    }


@router.post("/release-alert")
def subscribe_release_alerts(req: ReleaseAlertRequest) -> dict[str, Any]:
    """Capture public release notification signup into Dynamics 365 CRM + cds_intent_signals."""
    clean_email = req.email.strip().lower()
    if "@" not in clean_email:
        raise HTTPException(status_code=400, detail="Please enter a valid work email address.")

    display_name = (req.full_name or "").strip() or clean_email.split("@")[0]
    company_name = (req.company or "").strip() or clean_email.split("@")[-1]

    try:
        crm_res = persist_visitor_to_dynamics_crm(
            full_name=display_name,
            email=clean_email,
            company=company_name,
            cta_source="Public Release Alert Subscription",
            interest_notes=f"Alert Topic: {req.alert_topic}",
            utm_source=req.utm_source,
            utm_medium=req.utm_medium,
            utm_campaign=req.utm_campaign,
            referrer_url=req.referrer_url,
        )
    except Exception as exc:
        crm_res = {"crm_status": f"crm_deferred: {str(exc)[:120]}", "lead_id": None}

    session_hash = hashlib.sha256(req.session_id.encode("utf-8")).hexdigest()[:32]
    sig_payload: dict[str, Any] = {
        "cds_name": f"alert-{session_hash[:10]}",
        "cds_signal_type": 715000001,
        "cds_session_hash": session_hash,
        "cds_cta_source": "Release Alert Signup",
        "cds_visitor_email": clean_email[:200],
        "cds_visitor_company": company_name[:200],
        "cds_referral_detail": f"Release Alert ({req.alert_topic}) | {crm_res.get('crm_status', '')}"[:300],
    }
    if crm_res.get("lead_id"):
        sig_payload["cds_crm_lead_id"] = crm_res["lead_id"]
    if req.referrer_url:
        sig_payload["cds_referrer_url"] = req.referrer_url[:500]
    if req.utm_source:
        sig_payload["cds_utm_source"] = req.utm_source[:120]
    if req.utm_medium:
        sig_payload["cds_utm_medium"] = req.utm_medium[:120]
    if req.utm_campaign:
        sig_payload["cds_utm_campaign"] = req.utm_campaign[:150]

    try:
        dv.request("POST", "cds_intent_signals", json_body=sig_payload, prefer_representation=False)
    except Exception:
        # Fallback minimal payload if optional attribution columns are still propagating
        dv.request(
            "POST",
            "cds_intent_signals",
            json_body={
                "cds_name": f"alert-{session_hash[:10]}",
                "cds_signal_type": 715000001,
                "cds_session_hash": session_hash,
                "cds_referral_detail": f"Release Alert: {clean_email} ({req.alert_topic})"[:300],
            },
            prefer_representation=False,
        )

    notif_res = send_cds_notification(
        event_type="RELEASE_ALERT_SUBSCRIBED",
        recipient_email=clean_email,
        recipient_name=display_name,
        company=company_name,
        subject=f"Subscribed: Clear Data Solutions ({req.alert_topic})",
        body_text=(
            f"Hello {display_name},\n\n"
            f"You are now subscribed to ClearDataSolutionsInc.net updates for: {req.alert_topic}.\n"
            f"We will notify you automatically as new GovernanceFirst™ data products, Enterprise AI gateways, "
            f"and I-A-D capabilities roll out.\n\n"
            f"— Clear Data Solutions Inc."
        ),
        cc_operator=True,
    )

    return {
        "subscribed": True,
        "notification": notif_res,
        "crm_status": crm_res.get("crm_status", "recorded"),
        "message": f"You're subscribed! Release updates for '{req.alert_topic}' will be sent to {clean_email}.",
    }


@router.get("/storefront")
def get_storefront_cms() -> dict[str, Any]:
    """Return CMS blocks, brand variables, and the Governance-First Dimensions Repository (Header + default Details)."""
    records = dv_get(
        "cds_storefront_contents?$filter=cds_is_active eq true"
        "&$orderby=cds_display_order asc,cds_name asc"
        "&$select=cds_storefront_contentid,cds_name,cds_section_type,cds_header,"
        "cds_body_html,cds_icon_slug,cds_display_order"
    )

    variables: dict[str, str] = {}
    for r in records:
        if r.get("cds_section_type") == 715000000:
            variables[r["cds_name"]] = r.get("cds_header") or ""

    hero: dict[str, Any] | None = None
    cta_banner: dict[str, Any] | None = None
    services_header = render_tokens(
        "Beyond Certified Data Products: End-to-End Consulting, Modernization & Infrastructure Services",
        variables,
    )
    services_subtitle = render_tokens(
        "Whether you are retiring legacy servers, migrating multi-terabyte warehouses, or modernizing enterprise applications under {{brand_methodology_name}}™, Clear Data Solutions delivers turnkey execution.",
        variables,
    )
    service_offerings: list[dict[str, Any]] = []
    paradigm_section_title = render_tokens(
        "Why Enterprises Are Standardizing on Clear Data Solutions' {{brand_methodology_name}}™ Paradigm",
        variables,
    )

    for r in records:
        sec_type = r.get("cds_section_type")
        if sec_type == 715000000:
            continue
        if r.get("cds_name") == "paradigm_section_header":
            paradigm_section_title = render_tokens(r.get("cds_header"), variables)
            continue
        if r.get("cds_name") == "services_section_header":
            services_header = render_tokens(r.get("cds_header"), variables)
            if r.get("cds_body_html"):
                services_subtitle = render_tokens(r.get("cds_body_html"), variables)
            continue
        item = {
            "id": r["cds_storefront_contentid"],
            "key": r["cds_name"],
            "header": render_tokens(r.get("cds_header"), variables),
            "body_html": render_tokens(r.get("cds_body_html"), variables),
            "icon_slug": r.get("cds_icon_slug") or "shield",
            "display_order": r.get("cds_display_order") or 0,
        }
        if r["cds_name"].startswith("service_"):
            service_offerings.append(item)
        elif sec_type == 715000001 and hero is None:
            hero = item
        elif sec_type == 715000003 and cta_banner is None:
            cta_banner = item

    # Fetch Governance-First Dimension Headers & baseline Details
    headers = dv_get(
        "cds_dimension_headers?$filter=cds_is_active eq true"
        "&$orderby=cds_display_order asc,cds_name asc"
        "&$select=cds_dimension_headerid,cds_name,cds_slug,cds_category,cds_icon_slug,"
        "cds_summary_html,cds_default_playbook_html,cds_display_order"
    )
    details = dv_get(
        "cds_dimension_details?$filter=cds_is_active eq true"
        "&$orderby=cds_display_order asc,cds_name asc"
        "&$select=cds_dimension_detailid,cds_name,cds_detail_key,cds_metric_badge,"
        "cds_numeric_value,cds_body_html,cds_metadata_json,cds_display_order,"
        "_cds_dimension_header_id_value,_cds_product_id_value"
    )

    dimensions: list[dict[str, Any]] = []
    for h in headers:
        hid = h["cds_dimension_headerid"]
        cat_code = h.get("cds_category") or 715000000
        baseline_details = [
            {
                "id": d["cds_dimension_detailid"],
                "title": d["cds_name"],
                "detail_key": d.get("cds_detail_key") or "",
                "metric_badge": d.get("cds_metric_badge") or "",
                "numeric_value": d.get("cds_numeric_value"),
                "body_html": render_tokens(d.get("cds_body_html"), variables),
                "metadata": parse_json_safe(d.get("cds_metadata_json")),
            }
            for d in details
            if d.get("_cds_dimension_header_id_value") == hid and not d.get("_cds_product_id_value")
        ]
        dimensions.append(
            {
                "id": hid,
                "name": render_tokens(h["cds_name"], variables),
                "slug": h.get("cds_slug") or "",
                "category_code": cat_code,
                "category_label": CATEGORY_LABELS.get(cat_code, "Data Governance & Trust"),
                "icon_slug": h.get("cds_icon_slug") or "shield",
                "summary_html": render_tokens(h.get("cds_summary_html"), variables),
                "default_playbook_html": render_tokens(h.get("cds_default_playbook_html"), variables),
                "display_order": h.get("cds_display_order") or 0,
                "baseline_details": baseline_details,
            }
        )

    return {
        "variables": variables,
        "hero": hero,
        "paradigm_section_title": paradigm_section_title,
        "dimensions": dimensions,
        "services_section": {
            "header": services_header,
            "subtitle": services_subtitle,
            "offerings": service_offerings,
        },
        "cta_banner": cta_banner,
    }


@router.get("/dimensions")
def list_dimensions_repository() -> list[dict[str, Any]]:
    """Return full Header -> Detail Governance-First Dimensions Repository."""
    cms = get_storefront_cms()
    return cms["dimensions"]


@router.get("/roles")
def list_buyer_roles() -> list[dict]:
    records = dv_get(
        "cds_buyer_roles?$filter=cds_is_active eq true"
        "&$orderby=cds_display_order asc,cds_name asc"
        "&$select=cds_buyer_roleid,cds_name,cds_slug,cds_summary_html,cds_display_order"
    )
    return [
        {
            "id": r["cds_buyer_roleid"],
            "name": r["cds_name"],
            "slug": r.get("cds_slug") or "",
            "summary_html": r.get("cds_summary_html") or "",
        }
        for r in records
    ]


@router.get("/comfort-profiles")
def list_comfort_profiles() -> list[dict]:
    records = dv_get(
        "cds_comfort_profiles?$filter=cds_is_active eq true"
        "&$orderby=cds_display_order asc,cds_name asc"
        "&$select=cds_comfort_profileid,cds_name,cds_slug,cds_guidance_html,cds_is_guided_mode,cds_display_order"
    )
    return [
        {
            "id": r["cds_comfort_profileid"],
            "name": r["cds_name"],
            "slug": r.get("cds_slug") or "",
            "guidance_html": r.get("cds_guidance_html") or "",
            "is_guided_mode": bool(r.get("cds_is_guided_mode")),
        }
        for r in records
    ]


@router.get("/industries")
def list_industries() -> list[dict]:
    records = dv_get(
        "cds_industries?$orderby=cds_display_order asc,cds_name asc&$select=cds_industryid,cds_name,cds_slug,cds_display_order"
    )
    return [
        {"id": r["cds_industryid"], "name": r["cds_name"], "slug": r.get("cds_slug") or ""}
        for r in records
    ]


@router.get("/titles")
def list_titles(industry_id: str = Query(...)) -> dict:
    mappings = dv_get(
        f"cds_product_intent_maps?$filter=_cds_industry_id_value eq {industry_id}&$select=_cds_persona_id_value"
    )
    persona_ids = {m["_cds_persona_id_value"] for m in mappings if m.get("_cds_persona_id_value")}

    all_personas = dv_get(
        "cds_buyer_personas?$orderby=cds_name asc&$select=cds_buyer_personaid,cds_name,cds_slug,cds_seniority_tier"
    )

    filtered = [
        {
            "id": p["cds_buyer_personaid"],
            "name": p["cds_name"],
            "slug": p.get("cds_slug") or "",
            "seniority_tier": p.get("cds_seniority_tier"),
        }
        for p in all_personas
        if not persona_ids or p["cds_buyer_personaid"] in persona_ids
    ]
    return {"industry_id": industry_id, "titles": filtered}


@router.get("/problems")
def list_problems(industry_id: str = Query(...), persona_id: str = Query(...)) -> dict:
    mappings = dv_get(
        f"cds_product_intent_maps?$filter=_cds_industry_id_value eq {industry_id} "
        f"and _cds_persona_id_value eq {persona_id}&$select=_cds_problem_id_value"
    )
    problem_ids = {m["_cds_problem_id_value"] for m in mappings if m.get("_cds_problem_id_value")}

    all_problems = dv_get(
        "cds_business_problems?$orderby=cds_name asc&$select=cds_business_problemid,cds_name,cds_slug,cds_problem_summary"
    )

    filtered = [
        {
            "id": pr["cds_business_problemid"],
            "name": pr["cds_name"],
            "slug": pr.get("cds_slug") or "",
            "summary": pr.get("cds_problem_summary") or "",
        }
        for pr in all_problems
        if not problem_ids or pr["cds_business_problemid"] in problem_ids
    ]
    return {"industry_id": industry_id, "persona_id": persona_id, "problems": filtered}


def build_product_dimension_specs(
    product_ids: set[str],
    headers_by_id: dict[str, dict],
    all_details: list[dict],
) -> dict[str, dict[str, list[dict]]]:
    """Group product-specific and baseline dimension details by product_id -> dimension_slug."""
    by_prod: dict[str, dict[str, list[dict]]] = {}
    for pid in product_ids:
        grouped: dict[str, list[dict]] = {}
        for d in all_details:
            d_pid = d.get("_cds_product_id_value")
            if d_pid != pid:
                continue
            hid = d.get("_cds_dimension_header_id_value")
            hdr = headers_by_id.get(hid) if hid else None
            slug = hdr.get("cds_slug") if hdr else "general"
            grouped.setdefault(slug, []).append(
                {
                    "id": d["cds_dimension_detailid"],
                    "dimension_slug": slug,
                    "dimension_name": hdr["cds_name"] if hdr else "Governance Spec",
                    "title": d["cds_name"],
                    "detail_key": d.get("cds_detail_key") or "",
                    "metric_badge": d.get("cds_metric_badge") or "",
                    "numeric_value": d.get("cds_numeric_value"),
                    "body_html": d.get("cds_body_html") or "",
                    "metadata": parse_json_safe(d.get("cds_metadata_json")),
                }
            )
        by_prod[pid] = grouped
    return by_prod


@router.get("/catalog")
def get_enriched_catalog() -> list[dict]:
    """Return all published products enriched with their Governance-First Dimension Details (CBA, ROI, Licensing, Plan, Governance)."""
    select_cols = (
        "productid,productnumber,name,cds_product_version,cds_logo_url,"
        "cds_tooltip_summary,cds_tooltip_detail,cds_catalog_status,cds_provisioning_type"
    )
    all_published = dv_get(
        f"products?$filter=cds_catalog_status eq {int(CatalogStatus.PUBLISHED)}&$select={select_cols}"
    )
    headers = dv_get(
        "cds_dimension_headers?$filter=cds_is_active eq true&$select=cds_dimension_headerid,cds_name,cds_slug,cds_category"
    )
    headers_by_id = {h["cds_dimension_headerid"]: h for h in headers}
    details = dv_get(
        "cds_dimension_details?$filter=cds_is_active eq true&$orderby=cds_display_order asc"
        "&$select=cds_dimension_detailid,cds_name,cds_detail_key,cds_metric_badge,"
        "cds_numeric_value,cds_body_html,cds_metadata_json,_cds_dimension_header_id_value,_cds_product_id_value"
    )
    dim_specs = build_product_dimension_specs({p["productid"] for p in all_published}, headers_by_id, details)

    return [
        {
            "product_id": p["productid"],
            "sku": p["productnumber"],
            "name": p["name"],
            "version": p.get("cds_product_version") or "1.0.0",
            "logo_url": p.get("cds_logo_url") or "",
            "tooltip_summary": p.get("cds_tooltip_summary") or "",
            "tooltip_detail": p.get("cds_tooltip_detail") or "",
            "dimension_specs": dim_specs.get(p["productid"], {}),
            "cohort_also_explored": [],
        }
        for p in all_published
    ]


@router.get("/products")
def discover_products(
    industry_id: str = Query(...),
    persona_id: str = Query(...),
    problem_id: str = Query(...),
    buyer_role_id: Optional[str] = Query(default=None),
    comfort_profile_id: Optional[str] = Query(default=None),
) -> dict:
    filter_parts = [
        f"_cds_industry_id_value eq {industry_id}",
        f"_cds_persona_id_value eq {persona_id}",
        f"_cds_problem_id_value eq {problem_id}",
    ]
    mappings = dv_get(
        f"cds_product_intent_maps?$filter={' and '.join(filter_parts)}"
        "&$select=_cds_product_id_value,_cds_buyer_role_id_value,_cds_comfort_profile_id_value,cds_tailored_value_prop"
    )

    ranked_maps = sorted(
        mappings,
        key=lambda m: (
            bool(buyer_role_id and m.get("_cds_buyer_role_id_value") == buyer_role_id),
            bool(comfort_profile_id and m.get("_cds_comfort_profile_id_value") == comfort_profile_id),
        ),
        reverse=True,
    )

    hook_by_product: dict[str, str] = {}
    for m in ranked_maps:
        pid = m.get("_cds_product_id_value")
        if pid and pid not in hook_by_product:
            hook_by_product[pid] = m.get("cds_tailored_value_prop") or ""

    select_cols = (
        "productid,productnumber,name,cds_product_version,cds_logo_url,"
        "cds_tooltip_summary,cds_tooltip_detail,cds_catalog_status,cds_provisioning_type"
    )
    all_published = dv_get(
        f"products?$filter=cds_catalog_status eq {int(CatalogStatus.PUBLISHED)}&$select={select_cols}"
    )
    products_by_id = {p["productid"]: p for p in all_published}

    headers = dv_get(
        "cds_dimension_headers?$filter=cds_is_active eq true&$select=cds_dimension_headerid,cds_name,cds_slug,cds_category"
    )
    headers_by_id = {h["cds_dimension_headerid"]: h for h in headers}
    details = dv_get(
        "cds_dimension_details?$filter=cds_is_active eq true&$orderby=cds_display_order asc"
        "&$select=cds_dimension_detailid,cds_name,cds_detail_key,cds_metric_badge,"
        "cds_numeric_value,cds_body_html,cds_metadata_json,_cds_dimension_header_id_value,_cds_product_id_value"
    )
    dim_specs = build_product_dimension_specs(set(products_by_id.keys()), headers_by_id, details)

    try:
        reviews = dv_get(
            "cds_product_reviews?$filter=cds_moderation_status eq 715000001"
            "&$orderby=cds_is_featured desc,cds_rating desc"
        )
    except Exception:
        reviews = []

    affinities = dv_get(
        f"cds_product_affinities?$filter=_cds_industry_id_value eq {industry_id} "
        f"and _cds_persona_id_value eq {persona_id}"
        "&$orderby=cds_co_occurrence_rank asc"
        "&$select=_cds_anchor_product_id_value,_cds_recommended_product_id_value,"
        "cds_explored_share_pct,cds_purchased_share_pct"
    )

    suggested: list[dict] = []
    matched_ids = set(hook_by_product.keys()) if hook_by_product else set(products_by_id.keys())

    for pid in matched_ids:
        prod = products_by_id.get(pid)
        if not prod:
            continue

        prod_reviews = [r for r in reviews if r.get("_cds_product_id_value") == pid]
        ranked_reviews = sorted(
            prod_reviews,
            key=lambda r: (
                r.get("_cds_industry_id_value") == industry_id and r.get("_cds_persona_id_value") == persona_id,
                r.get("_cds_industry_id_value") == industry_id,
                bool(r.get("cds_is_featured")),
                r.get("cds_rating", 0),
            ),
            reverse=True,
        )
        top_review = ranked_reviews[0] if ranked_reviews else None
        avg_rating = (
            round(sum(r.get("cds_rating", 5) for r in prod_reviews) / len(prod_reviews), 1)
            if prod_reviews
            else None
        )

        cohort_peers = []
        for aff in affinities:
            if aff.get("_cds_anchor_product_id_value") == pid:
                rec_prod = products_by_id.get(aff.get("_cds_recommended_product_id_value"))
                if rec_prod:
                    cohort_peers.append(
                        {
                            "product_id": rec_prod["productid"],
                            "sku": rec_prod["productnumber"],
                            "name": rec_prod["name"],
                            "logo_url": rec_prod.get("cds_logo_url") or "",
                            "explored_pct": aff.get("cds_explored_share_pct") or 0,
                            "purchased_pct": aff.get("cds_purchased_share_pct") or 0,
                        }
                    )

        suggested.append(
            {
                "product_id": prod["productid"],
                "sku": prod["productnumber"],
                "name": prod["name"],
                "version": prod.get("cds_product_version") or "1.0.0",
                "logo_url": prod.get("cds_logo_url") or "",
                "tailored_hook": hook_by_product.get(pid, ""),
                "tooltip_summary": prod.get("cds_tooltip_summary") or "",
                "tooltip_detail": prod.get("cds_tooltip_detail") or "",
                "dimension_specs": dim_specs.get(pid, {}),
                "average_rating": avg_rating,
                "verified_review_count": sum(1 for r in prod_reviews if r.get("cds_is_verified_deployment")),
                "highlighted_review": (
                    {
                        "headline": top_review.get("cds_name") or top_review.get("cds_headline") or top_review.get("cds_title") or "Verified Deployment",
                        "rating": top_review.get("cds_rating", 5),
                        "reviewer_label": top_review.get("cds_reviewer_title_label") or "Verified Enterprise Buyer",
                        "verified_deployment": bool(top_review.get("cds_is_verified_deployment")),
                        "excerpt": top_review.get("cds_review_body") or "",
                    }
                    if top_review
                    else None
                ),
                "cohort_also_explored": cohort_peers,
            }
        )

    return {
        "cohort": {
            "industry_id": industry_id,
            "persona_id": persona_id,
            "problem_id": problem_id,
            "buyer_role_id": buyer_role_id,
            "comfort_profile_id": comfort_profile_id,
        },
        "suggested_products": suggested,
    }


@router.post("/signals")
def record_intent_signal(sig: SignalRequest) -> dict:
    session_hash = hashlib.sha256(sig.session_id.encode("utf-8")).hexdigest()[:32]
    payload: dict = {
        "cds_name": f"sig-{session_hash[:12]}",
        "cds_signal_type": sig.signal_type,
        "cds_session_hash": session_hash,
    }
    if sig.industry_id:
        payload["cds_industry_id@odata.bind"] = f"/cds_industries({sig.industry_id})"
    if sig.persona_id:
        payload["cds_persona_id@odata.bind"] = f"/cds_buyer_personas({sig.persona_id})"
    if sig.problem_id:
        payload["cds_problem_id@odata.bind"] = f"/cds_business_problems({sig.problem_id})"
    if sig.buyer_role_id:
        payload["cds_buyer_role_id@odata.bind"] = f"/cds_buyer_roles({sig.buyer_role_id})"
    if sig.comfort_profile_id:
        payload["cds_comfort_profile_id@odata.bind"] = f"/cds_comfort_profiles({sig.comfort_profile_id})"
    if sig.product_id:
        payload["cds_product_id@odata.bind"] = f"/products({sig.product_id})"
    if sig.referral_source is not None:
        payload["cds_referral_source"] = sig.referral_source
    if sig.referral_detail:
        payload["cds_referral_detail"] = sig.referral_detail[:300]
    if sig.referrer_url:
        payload["cds_referrer_url"] = sig.referrer_url[:500]
    if sig.utm_source:
        payload["cds_utm_source"] = sig.utm_source[:120]
    if sig.utm_medium:
        payload["cds_utm_medium"] = sig.utm_medium[:120]
    if sig.utm_campaign:
        payload["cds_utm_campaign"] = sig.utm_campaign[:150]
    if sig.target_cloud is not None:
        payload["cds_target_cloud"] = sig.target_cloud
    if sig.cloud_region_or_notes:
        payload["cds_cloud_region_or_notes"] = sig.cloud_region_or_notes[:250]
    if sig.cta_source:
        payload["cds_cta_source"] = sig.cta_source[:150]
    if sig.visitor_email:
        payload["cds_visitor_email"] = sig.visitor_email[:200]
    if sig.visitor_company:
        payload["cds_visitor_company"] = sig.visitor_company[:200]
    if sig.crm_lead_id:
        payload["cds_crm_lead_id"] = sig.crm_lead_id[:64]

    resp = dv.request("POST", "cds_intent_signals", json_body=payload, prefer_representation=False)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return {"recorded": True}


class PrecisionCalibrationRequest(BaseModel):
    session_id: str
    product_sku: str
    product_name: str
    contact_email: str
    cloud_provider: str = "Azure / AWS"
    scope_mode: str = "Metadata-Only Read Scan (Zero Customer Data Access)"
    industry_id: Optional[str] = None
    persona_id: Optional[str] = None
    buyer_role_id: Optional[str] = None
    referral_source: Optional[int] = None
    referral_detail: Optional[str] = None
    referrer_url: Optional[str] = None
    utm_source: Optional[str] = None
    utm_medium: Optional[str] = None
    utm_campaign: Optional[str] = None
    target_cloud: Optional[int] = None
    cloud_region_or_notes: Optional[str] = None
    notes: Optional[str] = None


@router.post("/precision-calibration")
def request_precision_cba_calibration(req: PrecisionCalibrationRequest) -> dict:
    """Log a buyer's request for environment-calibrated CBA/ROI modeling using least-privilege metadata inspection."""
    session_hash = hashlib.sha256(req.session_id.encode("utf-8")).hexdigest()[:32]
    payload: dict = {
        "cds_name": f"cba-cal-{req.product_sku}-{session_hash[:8]}",
        "cds_signal_type": 715000002,
        "cds_session_hash": session_hash,
    }
    if req.industry_id:
        payload["cds_industry_id@odata.bind"] = f"/cds_industries({req.industry_id})"
    if req.persona_id:
        payload["cds_persona_id@odata.bind"] = f"/cds_buyer_personas({req.persona_id})"
    if req.buyer_role_id:
        payload["cds_buyer_role_id@odata.bind"] = f"/cds_buyer_roles({req.buyer_role_id})"
    if req.referral_source is not None:
        payload["cds_referral_source"] = req.referral_source
    if req.referral_detail:
        payload["cds_referral_detail"] = req.referral_detail[:300]
    if req.referrer_url:
        payload["cds_referrer_url"] = req.referrer_url[:500]
    if req.utm_source:
        payload["cds_utm_source"] = req.utm_source[:120]
    if req.utm_medium:
        payload["cds_utm_medium"] = req.utm_medium[:120]
    if req.utm_campaign:
        payload["cds_utm_campaign"] = req.utm_campaign[:150]
    if req.target_cloud is not None:
        payload["cds_target_cloud"] = req.target_cloud
    if req.cloud_region_or_notes:
        payload["cds_cloud_region_or_notes"] = req.cloud_region_or_notes[:250]

    resp = dv.request("POST", "cds_intent_signals", json_body=payload, prefer_representation=False)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)

    return {
        "queued": True,
        "reference_id": f"CAL-{session_hash[:8].upper()}",
        "scope_mode": req.scope_mode,
        "governance_guarantee": "Read-only metadata & system-table telemetry scope only; zero raw PII or production payload egress.",
    }


class PicklistItemCreateRequest(BaseModel):
    domain: str  # "gate_roles" | "gate_goals"
    label: str


@router.get("/gate-picklists")
def get_cta_gate_picklists() -> dict[str, list[dict[str, Any]]]:
    """Infrastructure-as-Data (I-A-D): Load Title/Role and Primary Interest/Goal picklists from Dataverse."""
    roles = load_iad_domain("gate_roles")
    if not roles:
        roles = [
            {"slug": "ceo-president", "label": "CEO / President"},
            {"slug": "cfo-budget-director", "label": "CFO / Budget Director"},
            {"slug": "procurement-officer", "label": "Procurement Officer / Vendor Management"},
            {"slug": "vp-data-architect", "label": "VP Data & Analytics / Architect"},
            {"slug": "ciso-compliance", "label": "CISO / InfoSec & Compliance Officer"},
            {"slug": "cio-cto", "label": "CIO / Chief Technology Officer"},
        ]

    goals = load_iad_domain("gate_goals")
    if not goals:
        goals = [
            {"slug": "cba", "label": "Cost-Benefit Analysis (CBA) & Build-vs-Buy"},
            {"slug": "roi-payback", "label": "Defensible ROI & Payback Modeling"},
            {"slug": "databricks-lakehouse", "label": "Databricks Lakehouse & Unity Catalog DW"},
            {"slug": "azure-fabric-synapse", "label": "Azure Fabric / Synapse / SQL Modernization"},
            {"slug": "enterprise-ai-governance", "label": "Enterprise AI Governance & Token FinOps"},
            {"slug": "zero-pii-compliance", "label": "Zero-PII Masking & Regulatory Compliance"},
            {"slug": "finops-cost-control", "label": "Hard Spend Guardrails & Cloud Cost Control"},
        ]

    return {"roles": roles, "goals": goals}


@router.post("/gate-picklists")
def add_cta_gate_picklist_item(req: PicklistItemCreateRequest) -> dict[str, Any]:
    """Allow visitors/operators to add a new Title/Role or Primary Interest/Goal option directly into Dataverse I-A-D."""
    if req.domain not in ("gate_roles", "gate_goals"):
        raise HTTPException(status_code=400, detail="domain must be 'gate_roles' or 'gate_goals'")
    clean_label = req.label.strip()
    if not clean_label:
        raise HTTPException(status_code=400, detail="label cannot be empty")

    slug = re.sub(r"[^a-z0-9]+", "-", clean_label.lower()).strip("-")[:60] or "custom-item"
    cfg_name = f"{req.domain}_{slug}"[:100]

    existing = dv_get(f"cds_iad_configs?$filter=cds_name eq '{cfg_name}'&$select=cds_iad_configid,cds_label")
    if not existing:
        resp = dv.request(
            "POST",
            "cds_iad_configs",
            json_body={
                "cds_name": cfg_name,
                "cds_domain": req.domain,
                "cds_label": clean_label[:200],
                "cds_numeric_code": 99,
                "cds_display_order": 99,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": slug, "custom_added": True}),
            },
        )
        if not resp.ok:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)

    return {"added": True, "domain": req.domain, "slug": slug, "label": clean_label}


class EvaluationDraftSaveRequest(BaseModel):
    visitor_email: str
    draft_json: dict[str, Any]


@router.get("/draft")
def load_visitor_evaluation_draft(email: str = Query(...)) -> dict[str, Any]:
    """Load the visitor's saved Page 2 qualification, advisor persona, and scale draft from Dataverse."""
    clean_email = email.strip().lower()
    if not clean_email:
        raise HTTPException(status_code=400, detail="email is required")

    slug = re.sub(r"[^a-z0-9]+", "-", clean_email)[:60].strip("-")
    cfg_name = f"draft_{slug}"[:100]
    rows = dv_get(
        f"cds_iad_configs?$filter=cds_name eq '{cfg_name}' and cds_domain eq 'visitor_drafts'"
        "&$select=cds_iad_configid,cds_payload_json,modifiedon"
    )
    if not rows:
        return {"found": False, "draft": None}

    raw_json = rows[0].get("cds_payload_json") or "{}"
    return {
        "found": True,
        "draft": parse_json_safe(raw_json),
        "updated_at": rows[0].get("modifiedon"),
    }


@router.post("/draft")
def save_visitor_evaluation_draft(req: EvaluationDraftSaveRequest) -> dict[str, Any]:
    """Auto-save the visitor's Page 2 evaluation selections as a persistent Dataverse I-A-D draft."""
    clean_email = req.visitor_email.strip().lower()
    if not clean_email:
        raise HTTPException(status_code=400, detail="visitor_email is required")

    slug = re.sub(r"[^a-z0-9]+", "-", clean_email)[:60].strip("-")
    cfg_name = f"draft_{slug}"[:100]
    payload_str = json.dumps(req.draft_json)[:100000]

    existing = dv_get(
        f"cds_iad_configs?$filter=cds_name eq '{cfg_name}' and cds_domain eq 'visitor_drafts'"
        "&$select=cds_iad_configid"
    )
    body = {
        "cds_name": cfg_name,
        "cds_domain": "visitor_drafts",
        "cds_label": f"Draft: {clean_email}"[:200],
        "cds_numeric_code": 1,
        "cds_display_order": 1,
        "cds_is_active": True,
        "cds_payload_json": payload_str,
    }
    if existing:
        rec_id = existing[0]["cds_iad_configid"]
        dv.request("PATCH", f"cds_iad_configs({rec_id})", json_body=body, prefer_representation=False)
    else:
        resp = dv.request("POST", "cds_iad_configs", json_body=body)
        if not resp.ok:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)

    return {"saved": True, "email": clean_email}


@router.delete("/draft")
def clear_visitor_evaluation_draft(email: str = Query(...)) -> dict[str, Any]:
    """Clear the visitor's saved draft from Dataverse."""
    clean_email = email.strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", clean_email)[:60].strip("-")
    cfg_name = f"draft_{slug}"[:100]
    existing = dv_get(
        f"cds_iad_configs?$filter=cds_name eq '{cfg_name}' and cds_domain eq 'visitor_drafts'"
        "&$select=cds_iad_configid"
    )
    for row in existing:
        dv.request("DELETE", f"cds_iad_configs({row['cds_iad_configid']})", prefer_representation=False)
    return {"cleared": True}


@router.get("/admin-context")
def get_visitor_admin_context(email: Optional[str] = Query(default=None)) -> dict[str, Any]:
    """Check whether Admin Studio is enabled and whether the signed-in email holds an Admin RBAC tier."""
    return resolve_user_admin_context(email)


from pathlib import Path as _Path
from fastapi.responses import HTMLResponse as _HTMLResponse


@router.get("/admin-portal", response_class=_HTMLResponse, include_in_schema=False)
def open_admin_portal_ui(email: Optional[str] = Query(default=None)) -> _HTMLResponse:
    """
    Serve the Admin Studio UI directly on port 8000 when CDS_ENABLE_ADMIN_STUDIO=true
    and the email belongs to an authorized Admin RBAC group.
    """
    ctx = resolve_user_admin_context(email)
    if not (ctx.get("admin_enabled") and ctx.get("is_admin")):
        raise HTTPException(status_code=404, detail="Not Found")

    studio_html = _Path(__file__).resolve().parent.parent.parent.parent / "cds_admin_studio" / "static" / "studio.html"
    if not studio_html.exists():
        raise HTTPException(status_code=404, detail="Admin Studio UI not found.")

    html = studio_html.read_text(encoding="utf-8")
    html = html.replace("'/api/v1/", "'/v1/").replace("`/api/v1/", "`/v1/").replace('"/api${', '"${')
    html = html.replace(
        "const h = { 'X-Admin-Key': key, 'X-Admin-Email': email };",
        "const h = { 'X-Admin-Key': key, 'X-Admin-Email': email, 'X-Admin-Group': 'Admin' };"
    )
    return _HTMLResponse(content=html)
