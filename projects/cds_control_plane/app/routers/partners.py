import hashlib
import re
from typing import Any, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.iad_engine import load_iad_domain, persist_visitor_to_dynamics_crm
from app.services.dataverse import DataverseService

router = APIRouter(prefix="/v1/partners", tags=["Partner Onboarding & Co-Sell"])
dv = DataverseService()

PARTNER_TRACKS = [
    {
        "slug": "isv-publisher",
        "name": "Data Product & AI Accelerator Publisher (ISV)",
        "badge": "Up to 75% Revenue Share • Zero Infra Build",
        "commission_rate_pct": 25.0,
        "partner_keep_pct": 75.0,
        "client_value_hook": "Wrap your proprietary datasets or models in GovernanceFirst™ Unity Catalog PII masking, SLA contracts, and CFO-ready ROI models on day one.",
        "deliverables": [
            "Automated Unity Catalog column/row PII masking & Delta Sharing packaging",
            "Pre-modeled CBA/ROI calculator & compliance evidence cards for client buyers",
            "Multi-cloud syndication across Azure, AWS, and Microsoft Fabric workspaces",
        ],
    },
    {
        "slug": "systems-integrator",
        "name": "Systems Integrator & Advisory Partner (SI)",
        "badge": "Min. 20% Recurring Commission (Higher Tiers Based on Production) + 3.2x Services Pull-Through",
        "commission_rate_pct": 20.0,
        "partner_keep_pct": 100.0,
        "client_value_hook": "Walk into your very first client discovery call with live TCO, licensing caps, and a 21-day rollout plan—replacing stalled $150K feasibility studies with immediate billable delivery.",
        "deliverables": [
            "Day-1 Client Impact Kit: interactive ROI, licensing guardrails & 30-60-90 rollout blueprint",
            "Minimum 20% recurring commission—with higher percentage tiers unlocked by production volume",
            "Turnkey sandbox & least-privilege metadata scan backed by CDS Solutions Architects",
        ],
    },
    {
        "slug": "cloud-field-cosell",
        "name": "Cloud Field & Marketplace Co-Sell Rep (Azure / Databricks)",
        "badge": "Min. 20% Co-Sell Attribution Tier • 100% Consumption Quota Retirement",
        "commission_rate_pct": 20.0,
        "partner_keep_pct": 100.0,
        "client_value_hook": "Accelerate customer consumption and InfoSec sign-off with pre-certified NERC-CIP / SOC2 governance and hard FinOps spend guardrails.",
        "deliverables": [
            "Instant co-sell attribution link locked at first client session",
            "Zero-egress surprise hard spend caps that eliminate procurement blockers",
            "Joint architecture walkthroughs with dedicated CDS field engineers",
        ],
    },
]

PARTNER_VALUE_PILLARS = [
    {
        "id": "day1-client-proof",
        "category": "Day-1 Client Impact",
        "icon": "sparkles",
        "title": "Eliminate Stalled Feasibility Studies on Call #1",
        "summary": "Show your enterprise client pre-modeled CBA/ROI, hard spend caps, and NERC-CIP/SOC2 governance evidence in your very first meeting—cutting sales cycles by 60%.",
    },
    {
        "id": "instant-governance",
        "category": "GovernanceFirst™ Certification",
        "icon": "shield",
        "title": "Instant Unity Catalog & Dataverse Certification",
        "summary": "Focus on your domain IP while CDS enforces automated PII column masking, schema contracts, and 7-year immutable audit lineage out of the box.",
    },
    {
        "id": "recurring-margin",
        "category": "Partner Economics",
        "icon": "trending-up",
        "title": "Min. 20% Recurring Commission — Scaling With Production",
        "summary": "Start at a guaranteed minimum 20% recurring commission with higher percentage tiers unlocked as your production deployments scale—alongside high-margin advisory work.",
    },
    {
        "id": "attribution-lock",
        "category": "Deal Protection",
        "icon": "lock",
        "title": "First-Touch Co-Sell Attribution Protection",
        "summary": "Every partner receives a dedicated UTM & referral attribution link that locks deal registration into Dataverse the moment your client enters the marketplace.",
    },
    {
        "id": "multi-cloud-syndication",
        "category": "Distribution Scale",
        "icon": "layers",
        "title": "Publish Once, Syndicate Across Multi-Cloud",
        "summary": "Deliver certified data products seamlessly into client Azure Databricks, AWS Unity Catalog, and Microsoft Fabric environments without custom connectors.",
    },
    {
        "id": "joint-architects",
        "category": "Co-Delivery Support",
        "icon": "users",
        "title": "Backed by CDS Solutions Architects & Least-Privilege Scans",
        "summary": "Offer your clients board-grade precision TCO calibrations using our zero-data-exposure metadata scan protocol—supported end-to-end by CDS engineers.",
    },
]


class PartnerOnboardRequest(BaseModel):
    session_id: str
    organization_name: str
    contact_name: str
    contact_email: str
    partner_track: str
    primary_ecosystem: str
    target_industry: Optional[str] = None
    first_client_opportunity: Optional[str] = None


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return cleaned[:48] or "partner"


@router.get("/value-props")
def get_partner_value_props() -> dict[str, Any]:
    iad_pillars = load_iad_domain("partner_pillars")
    iad_tracks = load_iad_domain("partner_tracks")
    return {
        "methodology_name": "GovernanceFirst",
        "hero": {
            "eyebrow": "Clear Data Solutions Partner Ecosystem",
            "title": "Deliver Enterprise-Governed Data Products to Your Clients in 21 Days—Not 9 Months",
            "subtitle": (
                "Equip your team on day one with CFO-ready CBA/ROI models, automated Unity Catalog PII governance, "
                "and hard cost-control guardrails—turning stalled client evaluations into fast, recurring revenue."
            ),
        },
        "pillars": iad_pillars if iad_pillars else PARTNER_VALUE_PILLARS,
        "tracks": iad_tracks if iad_tracks else PARTNER_TRACKS,
    }


@router.post("/onboard")
def submit_partner_onboarding(req: PartnerOnboardRequest) -> dict[str, Any]:
    partner_slug = slugify(req.organization_name)
    session_hash = hashlib.sha256(f"{req.session_id}:{req.contact_email}".encode("utf-8")).hexdigest()[:32]

    track_info = next((t for t in PARTNER_TRACKS if t["slug"] == req.partner_track), PARTNER_TRACKS[1])

    crm_res = persist_visitor_to_dynamics_crm(
        full_name=req.contact_name,
        email=req.contact_email,
        company=req.organization_name,
        job_title=f"Partner ({req.partner_track})",
        cta_source="Partner Onboarding Registration",
        interest_notes=f"Ecosystem: {req.primary_ecosystem} | Industry: {req.target_industry or 'Multi-Vertical'} | Opp: {req.first_client_opportunity or 'N/A'}",
        utm_source="partner_portal",
        utm_medium=req.partner_track,
        utm_campaign=partner_slug,
    )

    payload: dict[str, Any] = {
        "cds_name": f"partner-{partner_slug[:24]}-{session_hash[:6]}",
        "cds_signal_type": 715000003,
        "cds_session_hash": session_hash,
        "cds_referral_source": 715000001 if "databricks" in req.primary_ecosystem.lower() else 715000000,
        "cds_utm_source": "partner_portal",
        "cds_utm_medium": req.partner_track,
        "cds_utm_campaign": partner_slug,
        "cds_referral_detail": f"{req.organization_name} ({req.contact_name} <{req.contact_email}>) | Ecosystem: {req.primary_ecosystem}"[:300],
    }

    if crm_res.get("lead_id"):
        payload["cds_crm_lead_id"] = crm_res["lead_id"]
    payload["cds_visitor_email"] = req.contact_email.strip().lower()[:200]
    payload["cds_visitor_company"] = req.organization_name[:200]
    resp = dv.request("POST", "cds_intent_signals", json_body=payload, prefer_representation=False)
    if not resp.ok:
        raise HTTPException(status_code=resp.status_code, detail=f"Dataverse error logging partner onboarding: {resp.text}")

    cosell_path = f"/ui?utm_source=partner&utm_medium={req.partner_track}&utm_campaign={partner_slug}"

    return {
        "onboarded": True,
        "partner_id": f"PTR-{session_hash[:8].upper()}",
        "organization_name": req.organization_name,
        "track": track_info["name"],
        "commission_summary": track_info["badge"],
        "cosell_referral_path": cosell_path,
        "next_steps": [
            {
                "step": 1,
                "window": "Immediate (Today)",
                "title": "Share Your Co-Sell Attribution Link with Your Client",
                "detail": f"Send {cosell_path} so your client can explore live CBA/ROI and governance specs while locking attribution to {req.organization_name}.",
            },
            {
                "step": 2,
                "window": "Within 24 Hours",
                "title": "Partner Portal & Dataverse Commission Activation",
                "detail": f"Your CDS Partner Manager provisions your co-sell agreement ({track_info['badge']}) and sandbox tenant.",
            },
            {
                "step": 3,
                "window": "Day 3–5",
                "title": "Joint Client Discovery & Least-Privilege Calibration",
                "detail": "Run a joint 30-minute client walkthrough or zero-data-exposure metadata scan to finalize the SOW.",
            },
        ],
    }
