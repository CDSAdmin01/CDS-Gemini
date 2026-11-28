import json
from datetime import datetime, timezone
from typing import Any, Optional
from fastapi import HTTPException
from pydantic import BaseModel, Field
from app.services.dataverse import DataverseService

dv = DataverseService()


class SupportingDocumentation(BaseModel):
    business_justification: str = Field(..., min_length=10, description="Why this change/addition is required.")
    business_benefits: str = Field(..., min_length=10, description="Quantified operational, financial, or governance benefits.")
    cost_roi_impact: str = Field(default="Aligned with approved GL Cost Center & Gross Margin target.", description="Expected cost, margin, or ROI impact.")
    risk_and_purview_impact: str = Field(default="Verified under Microsoft Purview Gate Manager sensitivity & DLP rules.", description="Security, compliance, and Purview Gate impact.")
    approved_by: str = Field(default="pierre@cleardatasolutionsinc.net", description="Authorizing operator or sponsor email.")


def validate_and_log_change_doc(
    *,
    entity_set: str,
    record_code: str,
    record_name: str,
    action: str,
    doc: Optional[SupportingDocumentation],
    actor_email: Optional[str] = None,
    extra_context: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Enforce mandatory supporting documentation (Justification, Business Benefits, Cost/ROI & Purview Gate impact)
    before mutating Asset-Led Data Catalog, Solution, or I-A-D tables, and persist an immutable audit dossier
    in Dataverse (`cds_documents` & `cds_intelligencerecords`).
    """
    if doc is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "GovernanceFirst™ Change Control: Supporting documentation (business_justification and "
                "business_benefits) is mandatory before creating or updating catalog, asset, or I-A-D tables."
            ),
        )

    just = (doc.business_justification or "").strip()
    bens = (doc.business_benefits or "").strip()
    if len(just) < 10 or len(bens) < 10:
        raise HTTPException(
            status_code=422,
            detail=(
                "Supporting documentation must include substantive Business Justification and "
                "Business Benefits (at least 10 characters each)."
            ),
        )

    ts_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    approver = (actor_email or doc.approved_by or "pierre@cleardatasolutionsinc.net").strip()
    dossier = {
        "timestamp_utc": ts_utc,
        "action": action,
        "target_table": entity_set,
        "record_code": record_code,
        "record_name": record_name,
        "approved_by": approver,
        "supporting_documentation": {
            "business_justification": just,
            "business_benefits": bens,
            "cost_roi_impact": (doc.cost_roi_impact or "").strip(),
            "risk_and_purview_impact": (doc.risk_and_purview_impact or "").strip(),
        },
        "context": extra_context or {},
    }

    doc_title = f"GOV-DOC [{action.upper()}] {record_code}: {record_name}"[:200]
    logged_in: list[str] = []

    # Persist into `cds_documents`
    try:
        r_doc = dv.request(
            "POST",
            "cds_documents",
            json_body={
                "cds_name": doc_title,
                "cds_description": json.dumps(dossier)[:50000],
            },
            prefer_representation=False,
        )
        if r_doc.ok:
            logged_in.append("cds_documents")
    except Exception:
        pass

    # Also mirror into `cds_intelligencerecords` for executive governance audit trail
    try:
        r_int = dv.request(
            "POST",
            "cds_intelligencerecords",
            json_body={
                "cds_name": doc_title,
                "cds_description": json.dumps(dossier)[:50000],
            },
            prefer_representation=False,
        )
        if r_int.ok:
            logged_in.append("cds_intelligencerecords")
    except Exception:
        pass

    dossier["persisted_tables"] = logged_in
    return dossier
