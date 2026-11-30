import json
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import quote, urlencode
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field
from app.change_control import SupportingDocumentation, validate_and_log_change_doc
from app.notifications import send_cds_notification
from app.services.dataverse import DataverseService

router = APIRouter(prefix="/v1/marketing", tags=["Marketing Campaign & UTM Launch Studio"])
dv = DataverseService()


def dv_get(path: str) -> list[dict[str, Any]]:
    resp = dv.request("GET", path, prefer_representation=False)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=f"Dataverse error on '{path}': {resp.text}")
    return resp.json().get("value", [])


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


class CampaignUpsertRequest(BaseModel):
    campaign_code: str
    name: str
    target_persona: str = "VP Data & Analytics / Enterprise Architect"
    target_sku: str = "CDS-AI-GATEWAY-PACK-V1"
    utm_source: str = "linkedin"
    utm_medium: str = "paid_social"
    utm_campaign: str = ""
    utm_sources: list[str] = Field(default_factory=list)
    utm_mediums: list[str] = Field(default_factory=list)
    utm_campaigns: list[str] = Field(default_factory=list)
    landing_path: str = "/ui#discover"
    value_hook: str = ""
    linkedin_post: str = ""
    email_subject: str = ""
    email_body: str = ""
    supporting_documentation: SupportingDocumentation


class ReleaseBroadcastRequest(BaseModel):
    subject: str = Field(..., min_length=5)
    headline: str = Field(..., min_length=5)
    body_text: str = Field(..., min_length=15)
    campaign_url: str = "https://cleardatasolutionsinc.net/ui"
    supporting_documentation: SupportingDocumentation


@router.get("/overview")
def get_marketing_overview(request: Request) -> dict[str, Any]:
    """
    Return GTM campaigns, tracked UTM URLs, live funnel attribution metrics from `cds_intent_signals`
    and `cds_environment_provisions`, plus Release Alert subscribers.
    """
    base_url = str(request.base_url).rstrip("/")
    rows = dv_get("cds_iad_configs?$filter=cds_domain eq 'marketing_campaigns' and cds_is_active eq true&$orderby=cds_display_order asc")
    signals = dv_get(
        "cds_intent_signals?$top=200&$orderby=createdon desc"
        "&$select=cds_intent_signalid,cds_name,cds_signal_type,cds_cta_source,cds_visitor_email,"
        "cds_visitor_company,cds_utm_source,cds_utm_medium,cds_utm_campaign,cds_referral_detail,createdon"
    )
    trials = dv_get(
        "cds_environment_provisions?$select=cds_environment_provisionid,cds_name,cds_visitor_email,"
        "cds_trial_status,cds_annual_contract_value_usd"
    )

    trials_by_email: dict[str, list[dict[str, Any]]] = {}
    for t in trials:
        em = (t.get("cds_visitor_email") or "").strip().lower()
        if em:
            trials_by_email.setdefault(em, []).append(t)

    campaigns: list[dict[str, Any]] = []
    for r in rows:
        meta = parse_json_safe(r.get("cds_payload_json"))
        sources = [x.strip() for x in (meta.get("utm_sources") or ([meta["utm_source"]] if meta.get("utm_source") else [])) if x and x.strip()]
        mediums = [x.strip() for x in (meta.get("utm_mediums") or ([meta["utm_medium"]] if meta.get("utm_medium") else [])) if x and x.strip()]
        camps = [x.strip() for x in (meta.get("utm_campaigns") or ([meta["utm_campaign"]] if meta.get("utm_campaign") else [])) if x and x.strip()]
        if not camps:
            continue
        if not sources:
            sources = ["linkedin"]
        if not mediums:
            mediums = ["paid_social"]

        landing = meta.get("landing_path") or "/ui#discover"
        path_only, _, hash_frag = landing.partition("#")
        tracked_urls: list[dict[str, str]] = []
        for src in sources:
            for med in mediums:
                for cmp in camps:
                    qs = urlencode({"utm_source": src, "utm_medium": med, "utm_campaign": cmp})
                    u = f"{base_url}{path_only}?{qs}" + (f"#{hash_frag}" if hash_frag else "")
                    tracked_urls.append({"utm_source": src, "utm_medium": med, "utm_campaign": cmp, "url": u})

        camp_set_lower = {c.lower() for c in camps}
        camp_sigs = [s for s in signals if (s.get("cds_utm_campaign") or "").strip().lower() in camp_set_lower]
        verified_emails = {
            (s.get("cds_visitor_email") or "").strip().lower()
            for s in camp_sigs
            if s.get("cds_visitor_email")
        }
        camp_trials = [t for em in verified_emails for t in trials_by_email.get(em, [])]
        attributed_arr = sum(
            int(t.get("cds_annual_contract_value_usd") or 0)
            for t in camp_trials
            if t.get("cds_trial_status") in ("ACTIVE_TRIAL", "CONVERTED_PAID")
        )

        meta["utm_sources"] = sources
        meta["utm_mediums"] = mediums
        meta["utm_campaigns"] = camps
        meta["tracked_urls"] = tracked_urls
        meta["tracked_url"] = tracked_urls[0]["url"] if tracked_urls else ""
        meta["metrics"] = {
            "signals_count": len(camp_sigs),
            "verified_leads_count": len(verified_emails),
            "trials_count": len(camp_trials),
            "attributed_arr_usd": attributed_arr,
        }
        campaigns.append(meta)

    subscribers_map: dict[str, dict[str, Any]] = {}
    for s in signals:
        em = (s.get("cds_visitor_email") or "").strip().lower()
        cta = (s.get("cds_cta_source") or "").lower()
        if em and ("release alert" in cta or "newsletter" in (s.get("cds_referral_detail") or "").lower()):
            if em not in subscribers_map:
                subscribers_map[em] = {
                    "email": em,
                    "company": s.get("cds_visitor_company") or "",
                    "detail": s.get("cds_referral_detail") or "Release Alert Subscriber",
                    "subscribed_on": s.get("createdon") or "",
                }

    return {
        "total_campaigns": len(campaigns),
        "total_subscribers": len(subscribers_map),
        "campaigns": campaigns,
        "subscribers": list(subscribers_map.values()),
    }


@router.post("/campaigns")
def create_or_update_campaign(
    req: CampaignUpsertRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Create or update a tracked GTM UTM campaign (supporting multi-select UTM checkboxes) with mandatory Supporting Documentation."""
    clean_code = req.campaign_code.strip().upper()[:60]
    sources = [x.strip().lower().replace(" ", "_") for x in (req.utm_sources or ([req.utm_source] if req.utm_source else [])) if x and x.strip()]
    mediums = [x.strip().lower().replace(" ", "_") for x in (req.utm_mediums or ([req.utm_medium] if req.utm_medium else [])) if x and x.strip()]
    camps = [x.strip().lower().replace(" ", "_") for x in (req.utm_campaigns or ([req.utm_campaign] if req.utm_campaign else [])) if x and x.strip()]

    if not sources:
        sources = ["linkedin"]
    if not mediums:
        mediums = ["paid_social"]
    if not camps:
        raise HTTPException(status_code=400, detail="Select or enter at least one utm_campaign value.")

    primary_src = sources[0]
    primary_med = mediums[0]
    primary_utm = camps[0][:80]

    dossier = validate_and_log_change_doc(
        entity_set="cds_iad_configs",
        record_code=clean_code,
        record_name=req.name.strip(),
        action="UPSERT_MARKETING_CAMPAIGN",
        doc=req.supporting_documentation,
        actor_email=x_admin_email,
        extra_context={"utm_campaigns": camps, "utm_sources": sources, "utm_mediums": mediums, "target_sku": req.target_sku},
    )

    cfg_name = f"mkt_camp_{clean_code.lower().replace('-', '_')}"[:100]
    payload_obj = {
        "cfg_name": cfg_name,
        "campaign_code": clean_code,
        "name": req.name.strip(),
        "target_persona": req.target_persona.strip(),
        "target_sku": req.target_sku.strip(),
        "utm_source": primary_src,
        "utm_medium": primary_med,
        "utm_campaign": primary_utm,
        "utm_sources": sources,
        "utm_mediums": mediums,
        "utm_campaigns": camps,
        "landing_path": req.landing_path.strip() or "/ui#discover",
        "value_hook": req.value_hook.strip(),
        "linkedin_post": req.linkedin_post.strip(),
        "email_subject": req.email_subject.strip(),
        "email_body": req.email_body.strip(),
    }

    q = quote(f"cds_name eq '{cfg_name}'", safe="= '()")
    existing = dv_get(f"cds_iad_configs?$filter={q}&$select=cds_iad_configid")
    body = {
        "cds_name": cfg_name,
        "cds_domain": "marketing_campaigns",
        "cds_label": req.name.strip()[:200],
        "cds_numeric_code": 1,
        "cds_display_order": 10,
        "cds_is_active": True,
        "cds_payload_json": json.dumps(payload_obj)[:50000],
    }
    if existing:
        dv.request("PATCH", f"cds_iad_configs({existing[0]['cds_iad_configid']})", json_body=body, prefer_representation=False)
    else:
        dv.request("POST", "cds_iad_configs", json_body=body, prefer_representation=False)

    return {"saved": True, "campaign_code": clean_code, "utm_campaign": clean_utm, "governance_dossier": dossier}


@router.post("/broadcast")
def send_release_broadcast(
    req: ReleaseBroadcastRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Send an executive release announcement to subscribed leads and log an immutable audit dossier."""
    dossier = validate_and_log_change_doc(
        entity_set="cds_documents",
        record_code="MKT-BROADCAST",
        record_name=req.headline.strip(),
        action="SEND_RELEASE_BROADCAST",
        doc=req.supporting_documentation,
        actor_email=x_admin_email,
    )

    signals = dv_get(
        "cds_intent_signals?$top=200&$orderby=createdon desc"
        "&$select=cds_cta_source,cds_visitor_email,cds_visitor_company,cds_referral_detail"
    )
    recipients: dict[str, str] = {}
    for s in signals:
        em = (s.get("cds_visitor_email") or "").strip().lower()
        cta = (s.get("cds_cta_source") or "").lower()
        if em and ("release alert" in cta or "newsletter" in (s.get("cds_referral_detail") or "").lower()):
            recipients[em] = s.get("cds_visitor_company") or ""

    if not recipients:
        recipients["pierre@cleardatasolutionsinc.net"] = "Clear Data Solutions Inc."

    sent_count = 0
    full_body = "\n\n".join([
        req.headline.strip(),
        req.body_text.strip(),
        f"Explore: {req.campaign_url.strip()}",
        "— Clear Data Solutions Inc.",
    ])
    for em, comp in recipients.items():
        send_cds_notification(
            event_type="MARKETING_RELEASE_BROADCAST",
            recipient_email=em,
            recipient_name=em.split("@")[0],
            company=comp,
            subject=req.subject.strip(),
            body_text=full_body,
            cc_operator=False,
        )
        sent_count += 1

    return {
        "broadcast_sent": True,
        "recipient_count": sent_count,
        "recipients": list(recipients.keys()),
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "governance_dossier": dossier,
    }


from app.rbac import resolve_user_admin_context


def require_marketing_operator(x_admin_email: Optional[str]) -> dict[str, Any]:
    ctx = resolve_user_admin_context(x_admin_email or "")
    if not ctx.get("is_admin") or int(ctx.get("level") or 0) < 30:
        raise HTTPException(status_code=403, detail="Admin RBAC authorization required to modify Marketing tables.")
    return ctx


class CalendarEventUpsertRequest(BaseModel):
    event_code: str
    campaign_code: str = "CAMP-CFO-FINOPS-2026"
    title: str
    channel: str = "LinkedIn Sponsored Content"
    scheduled_date: str
    end_date: Optional[str] = None
    owner_email: str = "pierre@cleardatasolutionsinc.net"
    budget_usd: float = 2500.0
    status: str = "SCHEDULED"
    target_audience: str = ""
    deliverables_notes: str = ""
    supporting_documentation: SupportingDocumentation


class DistributionListUpsertRequest(BaseModel):
    list_code: str
    name: str
    linked_campaign_code: str = "CAMP-CFO-FINOPS-2026"
    routing_owner: str = "pierre@cleardatasolutionsinc.net"
    auto_sync_rule: str = ""
    status: str = "ACTIVE"
    supporting_documentation: SupportingDocumentation


class DistributionMemberAddRequest(BaseModel):
    email: str
    full_name: str
    company: str = ""
    role: str = "Decision Maker"
    response_status: str = "VERIFIED_CTA_LEAD"
    last_interaction: str = "Added via Campaign Response Distribution List"
    utm_source: str = "direct"


class MarketingTableRecordUpsertRequest(BaseModel):
    record_id: Optional[str] = None
    domain: str  # "marketing_campaigns" | "marketing_calendar" | "marketing_distribution_lists"
    cds_name: str
    cds_label: str
    cds_display_order: int = 10
    cds_is_active: bool = True
    payload: dict[str, Any]
    supporting_documentation: SupportingDocumentation


@router.get("/calendar")
def list_campaign_calendar() -> dict[str, Any]:
    """Return Campaign Calendar events sorted chronologically."""
    rows = dv_get("cds_iad_configs?$filter=cds_domain eq 'marketing_calendar'&$orderby=cds_display_order asc")
    events: list[dict[str, Any]] = []
    for r in rows:
        meta = parse_json_safe(r.get("cds_payload_json"))
        meta["record_id"] = r.get("cds_iad_configid")
        meta["cds_name"] = r.get("cds_name")
        meta["is_active"] = bool(r.get("cds_is_active", True))
        events.append(meta)
    events.sort(key=lambda x: str(x.get("scheduled_date") or "9999-99-99"))
    return {"total": len(events), "events": events}


@router.post("/calendar")
def upsert_campaign_calendar_event(
    req: CalendarEventUpsertRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Create or update a Campaign Calendar entry with RBAC and Supporting Documentation enforcement."""
    require_marketing_operator(x_admin_email)
    clean_code = req.event_code.strip().upper()[:60]
    dossier = validate_and_log_change_doc(
        entity_set="cds_iad_configs",
        record_code=clean_code,
        record_name=req.title.strip(),
        action="UPSERT_CAMPAIGN_CALENDAR",
        doc=req.supporting_documentation,
        actor_email=x_admin_email,
        extra_context={"scheduled_date": req.scheduled_date, "campaign_code": req.campaign_code},
    )

    slug = clean_code.lower().replace("-", "_")[:70]
    cfg_name = f"mkt_cal_{slug}"[:100]
    payload_obj = {
        "cfg_name": cfg_name,
        "event_code": clean_code,
        "campaign_code": req.campaign_code.strip().upper(),
        "title": req.title.strip(),
        "channel": req.channel.strip(),
        "scheduled_date": req.scheduled_date.strip(),
        "end_date": (req.end_date or req.scheduled_date).strip(),
        "owner_email": req.owner_email.strip(),
        "budget_usd": float(req.budget_usd or 0),
        "status": req.status.strip().upper(),
        "target_audience": req.target_audience.strip(),
        "deliverables_notes": req.deliverables_notes.strip(),
    }

    q = quote(f"cds_name eq '{cfg_name}'", safe="= '()")
    existing = dv_get(f"cds_iad_configs?$filter={q}&$select=cds_iad_configid")
    body = {
        "cds_name": cfg_name,
        "cds_domain": "marketing_calendar",
        "cds_label": f"{req.scheduled_date.strip()} — {req.title.strip()}"[:200],
        "cds_numeric_code": 1,
        "cds_display_order": 10,
        "cds_is_active": True,
        "cds_payload_json": json.dumps(payload_obj)[:50000],
    }
    if existing:
        dv.request("PATCH", f"cds_iad_configs({existing[0]['cds_iad_configid']})", json_body=body, prefer_representation=False)
    else:
        dv.request("POST", "cds_iad_configs", json_body=body, prefer_representation=False)

    return {"saved": True, "event_code": clean_code, "governance_dossier": dossier}


@router.get("/distribution-lists")
def list_campaign_distribution_lists() -> dict[str, Any]:
    """Return Campaign Response Distribution Lists enriched with live UTM responder signals."""
    rows = dv_get("cds_iad_configs?$filter=cds_domain eq 'marketing_distribution_lists'&$orderby=cds_display_order asc")
    signals = dv_get(
        "cds_intent_signals?$top=150&$orderby=createdon desc"
        "&$select=cds_cta_source,cds_visitor_email,cds_visitor_company,cds_utm_source,cds_utm_campaign,cds_referral_detail,createdon"
    )
    lists: list[dict[str, Any]] = []
    for r in rows:
        meta = parse_json_safe(r.get("cds_payload_json"))
        meta["record_id"] = r.get("cds_iad_configid")
        meta["cds_name"] = r.get("cds_name")
        members = list(meta.get("members") or [])
        known_emails = {(m.get("email") or "").strip().lower() for m in members}

        # Merge matching live signals by utm_campaign or release alert
        linked_camp = (meta.get("linked_campaign_code") or "").lower()
        for s in signals:
            em = (s.get("cds_visitor_email") or "").strip().lower()
            if not em or em in known_emails:
                continue
            utm_c = (s.get("cds_utm_campaign") or "").lower()
            cta = (s.get("cds_cta_source") or "").lower()
            if (
                (linked_camp == "all_releases" and "release alert" in cta)
                or ("cfo" in linked_camp and "cfo" in utm_c)
                or ("purview" in linked_camp and "purview" in utm_c)
            ):
                known_emails.add(em)
                members.append(
                    {
                        "email": em,
                        "full_name": em.split("@")[0],
                        "company": s.get("cds_visitor_company") or "",
                        "role": "Inbound Storefront Responder",
                        "response_status": "LIVE_SIGNAL_CAPTURED",
                        "last_interaction": s.get("cds_referral_detail") or s.get("cds_cta_source") or "Inbound Signal",
                        "utm_source": s.get("cds_utm_source") or "direct",
                    }
                )
        meta["members"] = members
        meta["member_count"] = len(members)
        lists.append(meta)
    return {"total": len(lists), "distribution_lists": lists}


@router.post("/distribution-lists")
def upsert_campaign_distribution_list(
    req: DistributionListUpsertRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Create or update a Campaign Response Distribution List."""
    require_marketing_operator(x_admin_email)
    clean_code = req.list_code.strip().upper()[:60]
    dossier = validate_and_log_change_doc(
        entity_set="cds_iad_configs",
        record_code=clean_code,
        record_name=req.name.strip(),
        action="UPSERT_DISTRIBUTION_LIST",
        doc=req.supporting_documentation,
        actor_email=x_admin_email,
    )

    slug = clean_code.lower().replace("-", "_")[:70]
    cfg_name = f"mkt_dist_{slug}"[:100]
    q = quote(f"cds_name eq '{cfg_name}'", safe="= '()")
    existing = dv_get(f"cds_iad_configs?$filter={q}&$select=cds_iad_configid,cds_payload_json")
    existing_members = parse_json_safe(existing[0].get("cds_payload_json")).get("members", []) if existing else []

    payload_obj = {
        "cfg_name": cfg_name,
        "list_code": clean_code,
        "name": req.name.strip(),
        "linked_campaign_code": req.linked_campaign_code.strip().upper(),
        "routing_owner": req.routing_owner.strip(),
        "auto_sync_rule": req.auto_sync_rule.strip(),
        "status": req.status.strip().upper(),
        "members": existing_members,
    }
    body = {
        "cds_name": cfg_name,
        "cds_domain": "marketing_distribution_lists",
        "cds_label": req.name.strip()[:200],
        "cds_numeric_code": 1,
        "cds_display_order": 10,
        "cds_is_active": True,
        "cds_payload_json": json.dumps(payload_obj)[:50000],
    }
    if existing:
        dv.request("PATCH", f"cds_iad_configs({existing[0]['cds_iad_configid']})", json_body=body, prefer_representation=False)
    else:
        dv.request("POST", "cds_iad_configs", json_body=body, prefer_representation=False)

    return {"saved": True, "list_code": clean_code, "governance_dossier": dossier}


@router.post("/distribution-lists/{list_code}/members")
def add_member_to_distribution_list(
    list_code: str,
    req: DistributionMemberAddRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Append or update a responder contact inside a Campaign Response Distribution List."""
    require_marketing_operator(x_admin_email)
    clean_code = list_code.strip().upper()
    rows = dv_get("cds_iad_configs?$filter=cds_domain eq 'marketing_distribution_lists'&$select=cds_iad_configid,cds_payload_json")
    target_row = None
    target_meta: dict[str, Any] = {}
    for r in rows:
        m = parse_json_safe(r.get("cds_payload_json"))
        if (m.get("list_code") or "").upper() == clean_code:
            target_row = r
            target_meta = m
            break
    if not target_row:
        raise HTTPException(status_code=404, detail=f"Distribution list '{clean_code}' not found.")

    members = [x for x in (target_meta.get("members") or []) if (x.get("email") or "").lower() != req.email.strip().lower()]
    members.append(
        {
            "email": req.email.strip().lower(),
            "full_name": req.full_name.strip(),
            "company": req.company.strip(),
            "role": req.role.strip(),
            "response_status": req.response_status.strip().upper(),
            "last_interaction": req.last_interaction.strip(),
            "utm_source": req.utm_source.strip(),
        }
    )
    target_meta["members"] = members
    dv.request(
        "PATCH",
        f"cds_iad_configs({target_row['cds_iad_configid']})",
        json_body={"cds_payload_json": json.dumps(target_meta)[:50000]},
        prefer_representation=False,
    )
    return {"added": True, "list_code": clean_code, "member_count": len(members)}


@router.get("/tables")
def get_underlying_marketing_tables(
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Return raw records across all underlying Dataverse Marketing tables for Tab 10 (`10. Mkt tables`)."""
    caller = require_marketing_operator(x_admin_email)
    iad_rows = dv_get(
        "cds_iad_configs?$filter=cds_domain eq 'marketing_campaigns' or cds_domain eq 'marketing_calendar' or cds_domain eq 'marketing_distribution_lists'"
        "&$orderby=cds_domain asc,cds_display_order asc"
        "&$select=cds_iad_configid,cds_name,cds_domain,cds_label,cds_display_order,cds_is_active,cds_payload_json,modifiedon"
    )
    signals = dv_get(
        "cds_intent_signals?$top=50&$orderby=createdon desc"
        "&$select=cds_intent_signalid,cds_name,cds_cta_source,cds_visitor_email,cds_visitor_company,cds_utm_source,cds_utm_medium,cds_utm_campaign,cds_referral_detail,createdon"
    )
    return {
        "caller": caller,
        "iad_marketing_records": iad_rows,
        "intent_signals": signals,
    }


@router.post("/tables/record")
def upsert_underlying_marketing_table_record(
    req: MarketingTableRecordUpsertRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Create or update a record directly in an underlying Marketing Dataverse table (`cds_iad_configs`) under RBAC + Supporting Docs."""
    caller = require_marketing_operator(x_admin_email)
    if int(caller.get("level") or 0) < 50:
        raise HTTPException(status_code=403, detail="Admin User (Lvl 50+) or Platform Admin required to edit underlying Marketing tables.")

    allowed_domains = {"marketing_campaigns", "marketing_calendar", "marketing_distribution_lists"}
    if req.domain not in allowed_domains:
        raise HTTPException(status_code=400, detail=f"Invalid marketing domain '{req.domain}'. Allowed: {sorted(allowed_domains)}")

    dossier = validate_and_log_change_doc(
        entity_set="cds_iad_configs",
        record_code=req.cds_name.strip(),
        record_name=req.cds_label.strip(),
        action=f"MKT_TABLE_UPSERT_{req.domain.upper()}",
        doc=req.supporting_documentation,
        actor_email=x_admin_email,
    )

    body = {
        "cds_name": req.cds_name.strip()[:100],
        "cds_domain": req.domain,
        "cds_label": req.cds_label.strip()[:200],
        "cds_numeric_code": 1,
        "cds_display_order": int(req.cds_display_order or 10),
        "cds_is_active": bool(req.cds_is_active),
        "cds_payload_json": json.dumps(req.payload)[:50000],
    }
    if req.record_id:
        dv.request("PATCH", f"cds_iad_configs({req.record_id})", json_body=body, prefer_representation=False)
        return {"updated": True, "record_id": req.record_id, "governance_dossier": dossier}

    esc = req.cds_name.strip().replace("'", "''")
    q = quote(f"cds_name eq '{esc}'", safe="= '()")
    existing = dv_get(f"cds_iad_configs?$filter={q}&$select=cds_iad_configid")
    if existing:
        rid = existing[0]["cds_iad_configid"]
        dv.request("PATCH", f"cds_iad_configs({rid})", json_body=body, prefer_representation=False)
        return {"updated": True, "record_id": rid, "governance_dossier": dossier}

    resp = dv.request("POST", "cds_iad_configs", json_body=body)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return {"created": True, "record_id": resp.json().get("cds_iad_configid"), "governance_dossier": dossier}


@router.delete("/tables/record/{record_id}")
def delete_underlying_marketing_table_record(
    record_id: str,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Delete a record from an underlying Marketing table (Platform Admin Lvl 80+ only)."""
    caller = require_marketing_operator(x_admin_email)
    if int(caller.get("level") or 0) < 80:
        raise HTTPException(status_code=403, detail="Platform Admin (Lvl 80+) required to delete Marketing table records.")
    dv.request("DELETE", f"cds_iad_configs({record_id})", prefer_representation=False)
    return {"deleted": True, "record_id": record_id}


class SearchTagUpsertRequest(BaseModel):
    tag: str
    surface: str = "Admin Studio"
    target_tab: str = "marketing"
    keywords: list[str] = Field(default_factory=list)
    description: str = ""


@router.get("/search-tags")
def list_search_tags(q: str = "") -> dict[str, Any]:
    """Return searchable screen & capability tags from Dataverse `cds_iad_configs` (`domain='search_tags'`)."""
    rows = dv_get("cds_iad_configs?$filter=cds_domain eq 'search_tags' and cds_is_active eq true&$orderby=cds_display_order asc")
    needle = q.strip().lower()
    items: list[dict[str, Any]] = []
    for r in rows:
        meta = parse_json_safe(r.get("cds_payload_json"))
        if not meta.get("tag"):
            continue
        if needle:
            haystack = " ".join([
                meta.get("tag", ""),
                meta.get("surface", ""),
                meta.get("description", ""),
                " ".join(meta.get("keywords") or []),
            ]).lower()
            if needle not in haystack:
                continue
        items.append(meta)
    return {"total": len(items), "tags": items}


@router.post("/search-tags")
def upsert_search_tag(
    req: SearchTagUpsertRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Register or update a search tag for a screen or storefront capability."""
    require_marketing_operator(x_admin_email)
    slug = "".join(ch if ch.isalnum() else "_" for ch in req.tag.strip().lower()).strip("_")[:60]
    cfg_name = f"tag_{slug}"[:100]
    payload_obj = {
        "cfg_name": cfg_name,
        "tag": req.tag.strip(),
        "surface": req.surface.strip(),
        "target_tab": req.target_tab.strip(),
        "keywords": [k.strip().lower() for k in req.keywords if k.strip()],
        "description": req.description.strip(),
    }
    esc = cfg_name.replace("'", "''")
    flt = quote(f"cds_name eq '{esc}'", safe="= '()")
    existing = dv_get(f"cds_iad_configs?$filter={flt}&$select=cds_iad_configid")
    body = {
        "cds_name": cfg_name,
        "cds_domain": "search_tags",
        "cds_label": req.tag.strip()[:200],
        "cds_numeric_code": 1,
        "cds_display_order": 50,
        "cds_is_active": True,
        "cds_payload_json": json.dumps(payload_obj)[:50000],
    }
    if existing:
        dv.request("PATCH", f"cds_iad_configs({existing[0]['cds_iad_configid']})", json_body=body, prefer_representation=False)
    else:
        dv.request("POST", "cds_iad_configs", json_body=body, prefer_representation=False)
    return {"saved": True, "tag": payload_obj}


class TagsVisibilityUpdateRequest(BaseModel):
    show_admin_tags: bool = True
    show_storefront_tags: bool = True


@router.get("/tags-visibility")
def get_tags_visibility() -> dict[str, Any]:
    """Return global ON/OFF display flags for Admin Studio and Public Storefront (/ui) search tags."""
    flt = quote("cds_name eq 'ui_tags_display_config'", safe="= '()")
    rows = dv_get(f"cds_iad_configs?$filter={flt}&$select=cds_iad_configid,cds_is_active,cds_payload_json")
    if not rows:
        return {"show_admin_tags": True, "show_storefront_tags": True}
    meta = parse_json_safe(rows[0].get("cds_payload_json"))
    return {
        "show_admin_tags": bool(meta.get("show_admin_tags", True)),
        "show_storefront_tags": bool(meta.get("show_storefront_tags", True)),
    }


@router.post("/tags-visibility")
def update_tags_visibility(
    req: TagsVisibilityUpdateRequest,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """Toggle Admin Studio and/or Public Storefront (/ui) search tags display ON or OFF in Dataverse."""
    require_marketing_operator(x_admin_email)
    payload_obj = {
        "show_admin_tags": bool(req.show_admin_tags),
        "show_storefront_tags": bool(req.show_storefront_tags),
        "updated_by": (x_admin_email or "").strip(),
        "updated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }
    flt = quote("cds_name eq 'ui_tags_display_config'", safe="= '()")
    existing = dv_get(f"cds_iad_configs?$filter={flt}&$select=cds_iad_configid")
    body = {
        "cds_name": "ui_tags_display_config",
        "cds_domain": "search_tags",
        "cds_label": "Global Search Tags Display Toggle (Admin Studio & Storefront)",
        "cds_numeric_code": 1,
        "cds_display_order": 0,
        "cds_is_active": True,
        "cds_payload_json": json.dumps(payload_obj),
    }
    if existing:
        dv.request("PATCH", f"cds_iad_configs({existing[0]['cds_iad_configid']})", json_body=body, prefer_representation=False)
    else:
        dv.request("POST", "cds_iad_configs", json_body=body, prefer_representation=False)
    return {"saved": True, **payload_obj}
