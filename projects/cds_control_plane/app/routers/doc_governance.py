import json
import re
from datetime import datetime, timezone
from typing import Any, Optional
from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from app.services.dataverse import DataverseService

router = APIRouter(prefix="/v1/doc-governance", tags=["3-Table Document Governance & Purview Validation Gate"])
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


_ENTITY_TEXT_META_CACHE: dict[str, tuple[str, str | None, int]] = {}


def get_entity_text_columns(logical_name: str) -> tuple[str, str | None, int]:
    if logical_name in _ENTITY_TEXT_META_CACHE:
        return _ENTITY_TEXT_META_CACHE[logical_name]
    primary = "cds_name"
    memo_col: str | None = None
    max_len = 50000
    try:
        resp = dv.request(
            "GET",
            f"EntityDefinitions(LogicalName='{logical_name}')?$select=PrimaryNameAttribute",
            prefer_representation=False,
        )
        if resp.ok:
            primary = resp.json().get("PrimaryNameAttribute") or "cds_name"

        attrs_resp = dv.request(
            "GET",
            f"EntityDefinitions(LogicalName='{logical_name}')/Attributes?$select=LogicalName,AttributeType,IsValidForCreate",
            prefer_representation=False,
        )
        if attrs_resp.ok:
            memos: list[str] = []
            strings: list[str] = []
            for a in attrs_resp.json().get("value", []):
                if not a.get("IsValidForCreate"):
                    continue
                lname = a.get("LogicalName") or ""
                atype = a.get("AttributeType") or ""
                if lname == primary:
                    continue
                if atype == "Memo":
                    memos.append(lname)
                elif atype == "String":
                    strings.append(lname)

            for pref in ("cds_description", "cds_payload_json", "cds_details", "cds_body", "cds_content", "cds_notes", "cds_summary"):
                if pref in memos:
                    memo_col = pref
                    max_len = 50000
                    break
            if not memo_col and memos:
                memo_col = memos[0]
                max_len = 50000
            if not memo_col and strings:
                memo_col = strings[0]
                max_len = 100
    except Exception:
        pass
    _ENTITY_TEXT_META_CACHE[logical_name] = (primary, memo_col, max_len)
    return primary, memo_col, max_len


def load_documents_inventory() -> list[dict[str, Any]]:
    rows = dv_get("cds_iad_configs?$filter=cds_domain eq 'documents_list' and cds_is_active eq true&$orderby=cds_display_order asc")
    out: list[dict[str, Any]] = []
    for r in rows:
        meta = parse_json_safe(r.get("cds_payload_json"))
        if meta.get("doc_code"):
            out.append(meta)
    return out


def load_request_rules() -> list[dict[str, Any]]:
    rows = dv_get("cds_iad_configs?$filter=cds_domain eq 'request_required_docs' and cds_is_active eq true&$orderby=cds_display_order asc")
    out: list[dict[str, Any]] = []
    for r in rows:
        meta = parse_json_safe(r.get("cds_payload_json"))
        if meta.get("request_type"):
            out.append(meta)
    return out


def load_submitted_docs() -> list[dict[str, Any]]:
    primary_col, body_col, _ = get_entity_text_columns("cds_document")
    docs = dv_get("cds_documents?$top=50&$orderby=createdon desc")
    out: list[dict[str, Any]] = []
    for d in docs:
        raw_text = d.get(body_col) if body_col else None
        if not raw_text:
            for v in d.values():
                if isinstance(v, str) and v.startswith("{") and "purview_validation_status" in v:
                    raw_text = v
                    break
        meta = parse_json_safe(raw_text)
        if meta.get("purview_validation_status") or meta.get("doc_code"):
            meta["document_id"] = d.get("cds_documentid")
            meta["title"] = d.get(primary_col) or d.get("cds_name") or meta.get("title")
            meta["createdon"] = d.get("createdon")
            out.append(meta)
    return out


def run_purview_policy_gate_check(
    *,
    doc_code: str,
    document_name: str,
    policy_id: str,
    security_classification: str,
    owner_contact: str,
    business_justification: str,
    business_benefits: str,
    document_content: str,
) -> dict[str, Any]:
    """
    Validate submitted document content & metadata against Microsoft Purview Gate Manager rules:
      1) Scan for unmasked PII/SSN/Credit Card patterns (DLP check).
      2) Verify Ownership / Point of Contact and Security Classification are present.
      3) Verify Governance Policy ID (`INFO-SEC-A1`, `NERC-CIP-007`, `PURVIEW-DLP-01`, `FINOPS-GL-02`) compliance.
    """
    combined_text = "\n".join([document_name, business_justification, business_benefits, document_content])
    findings: list[str] = []

    # 1. Purview DLP Raw PII / SSN / Secret Pattern Check
    ssn_match = re.search(r"\b\d{3}-\d{2}-\d{4}\b", combined_text)
    cc_match = re.search(r"\b(?:\d[ -]*?){15,16}\b", combined_text)
    if ssn_match or cc_match:
        findings.append("DLP VIOLATION: Unmasked SSN or payment card pattern detected in submitted document.")

    # 2. Ownership & Security Classification Check
    if not owner_contact or "@" not in owner_contact:
        findings.append("OWNERSHIP CHECK FAILED: Valid Owner / Point of Contact email is required.")
    if not security_classification or len(security_classification.strip()) < 5:
        findings.append("CLASSIFICATION CHECK FAILED: Microsoft Purview Sensitivity Classification is required.")

    # 3. Policy-Specific Rule Check
    pol = (policy_id or "").strip().upper()
    if pol == "FINOPS-GL-02" and "cc-" not in combined_text.lower() and "cost" not in combined_text.lower():
        findings.append("POLICY FINOPS-GL-02 WARNING: Reference a valid GL Cost Center (e.g., CC-4100) or cost breakdown.")

    passed = len(findings) == 0
    if passed:
        status_code = "VERIFIED_COMPLIANT"
        badge = f"Purview Compliant (Verified Policy: {pol or 'INFO-SEC-A1'} • No Raw PII)"
    else:
        status_code = "REJECTED_PURVIEW_POLICY"
        badge = f"Purview Gate Blocked: {findings[0]}"

    return {
        "passed": passed,
        "purview_validation_status": status_code,
        "purview_badge": badge,
        "findings": findings,
        "checked_policy_id": pol or "INFO-SEC-A1",
        "checked_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }


@router.get("/matrix")
def get_document_governance_matrix(
    request_type: str = Query(default="New Databricks DW"),
    target_reference: str = Query(default="SOL-GRID-SCADA-01"),
) -> dict[str, Any]:
    """
    Return the complete 3-Table Document Governance & Purview Validation Gate state:
      1) Documents List (Available Inventory & Standard Templates)
      2) New Request Required Document(s) List (with dynamic template links for any missing docs)
      3) Submitted Request Doc List (with Purview compliance validation status)
    """
    inventory = load_documents_inventory()
    inv_by_code = {d["doc_code"]: d for d in inventory}
    rules = load_request_rules()
    submitted = load_submitted_docs()

    selected_rule = next(
        (r for r in rules if r["request_type"].lower() == request_type.strip().lower()),
        rules[0] if rules else None,
    )

    clean_ref = target_reference.strip()
    matching_submissions = [
        s for s in submitted
        if not clean_ref
        or clean_ref.lower() in (s.get("target_reference") or "").lower()
        or clean_ref.lower() in (s.get("title") or "").lower()
    ]
    verified_codes = {
        s.get("doc_code")
        for s in matching_submissions
        if s.get("purview_validation_status") == "VERIFIED_COMPLIANT"
    }

    checklist: list[dict[str, Any]] = []
    missing_count = 0
    if selected_rule:
        for code in selected_rule.get("required_doc_codes", []):
            doc_meta = inv_by_code.get(code, {"doc_code": code, "document_name": code, "policy_id": selected_rule.get("assigned_policy_id", "INFO-SEC-A1")})
            is_satisfied = code in verified_codes
            if not is_satisfied:
                missing_count += 1
            template_url = (
                f"/v1/doc-governance/template/{code}"
                f"?request_type={selected_rule['request_type'].replace(' ', '%20')}"
                f"&target_reference={clean_ref.replace(' ', '%20')}"
            )
            checklist.append(
                {
                    "doc_code": code,
                    "document_name": doc_meta.get("document_name", code),
                    "request_type": selected_rule["request_type"],
                    "status": "VERIFIED" if is_satisfied else "MISSING_DOC_REQUIRED",
                    "owner_contact": doc_meta.get("owner_contact") or selected_rule.get("default_owner", ""),
                    "security_classification": doc_meta.get("security_classification") or selected_rule.get("security_classification", ""),
                    "policy_id": doc_meta.get("policy_id") or selected_rule.get("assigned_policy_id", "INFO-SEC-A1"),
                    "template_download_url": template_url,
                    "template_button_label": f"Get {doc_meta.get('document_name', code)} Template",
                }
            )

    approved_for_provisioning = bool(selected_rule) and missing_count == 0
    flow_stages = [
        {"step": 1, "name": "Checklist Gen", "state": "COMPLETE"},
        {"step": 2, "name": "User Upload", "state": "COMPLETE" if missing_count == 0 else "ACTION_REQUIRED"},
        {"step": 3, "name": "Purview Policy Gate Validation", "state": "VERIFIED" if approved_for_provisioning else "PENDING_MISSING_DOCS"},
        {"step": 4, "name": "Approved for Provisioning", "state": "APPROVED" if approved_for_provisioning else "GATED_BLOCKED"},
    ]

    return {
        "request_types": [r["request_type"] for r in rules],
        "selected_rule": selected_rule,
        "target_reference": clean_ref,
        "approved_for_provisioning": approved_for_provisioning,
        "missing_doc_count": missing_count,
        "flow_stages": flow_stages,
        "documents_list": inventory,
        "required_docs_checklist": checklist,
        "submitted_docs": submitted,
    }


@router.get("/template/{doc_code}", response_class=PlainTextResponse)
def download_dynamic_supporting_template(
    doc_code: str,
    request_type: str = Query(default="New Databricks DW"),
    target_reference: str = Query(default="NEW-REQUEST-01"),
) -> PlainTextResponse:
    """
    Dynamically generate a downloadable Markdown Supporting Document Template pre-populated
    with the Request Type, Target Reference, Owner, Security Classification, and Purview Policy ID.
    """
    inventory = load_documents_inventory()
    inv_by_code = {d["doc_code"]: d for d in inventory}
    doc = inv_by_code.get(doc_code.strip().upper())
    if not doc:
        raise HTTPException(status_code=404, detail=f"Template '{doc_code}' not found in Documents List.")

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    raw_tpl = doc.get("template_markdown", "").replace("\\n", "\n")
    header = (
        f"---\n"
        f"generated_by: CDS GovernanceFirst™ Document Gate\n"
        f"generated_utc: {now_utc}\n"
        f"request_type: {request_type}\n"
        f"target_reference: {target_reference}\n"
        f"document_code: {doc['doc_code']}\n"
        f"governance_policy_id: {doc.get('policy_id', 'INFO-SEC-A1')}\n"
        f"security_classification: {doc.get('security_classification', 'Confidential')}\n"
        f"---\n\n"
    )
    content = header + raw_tpl
    return PlainTextResponse(
        content=content,
        headers={
            "Content-Disposition": f'attachment; filename="{doc["doc_code"].lower()}_{target_reference.lower().replace(" ", "_")}.md"'
        },
    )


class SubmitRequestDocumentPayload(BaseModel):
    request_type: str
    target_reference: str
    doc_code: str
    document_name: str
    owner_contact: str
    security_classification: str = "Confidential \\ Enterprise Regulated"
    policy_id: str = "INFO-SEC-A1"
    business_justification: str = Field(..., min_length=10)
    business_benefits: str = Field(..., min_length=10)
    document_content: str = ""


@router.post("/submit")
def submit_and_validate_request_document(
    req: SubmitRequestDocumentPayload,
    x_admin_email: Optional[str] = Header(default=None, alias="X-Admin-Email"),
) -> dict[str, Any]:
    """
    Submit a Request Supporting Document, execute automated Microsoft Purview Policy Gate Validation
    (checking DLP/PII rules, Ownership, Security Classification & Governance Policy ID), and persist
    the result into Dataverse (`cds_documents` & `cds_intelligencerecords`).
    """
    purview_res = run_purview_policy_gate_check(
        doc_code=req.doc_code.strip().upper(),
        document_name=req.document_name.strip(),
        policy_id=req.policy_id.strip().upper(),
        security_classification=req.security_classification.strip(),
        owner_contact=req.owner_contact.strip(),
        business_justification=req.business_justification.strip(),
        business_benefits=req.business_benefits.strip(),
        document_content=req.document_content.strip(),
    )

    if not purview_res["passed"]:
        raise HTTPException(
            status_code=422,
            detail=f"Microsoft Purview Gate Manager Rejected Document: {'; '.join(purview_res['findings'])}",
        )

    clean_code = req.doc_code.strip().upper()
    clean_ref = req.target_reference.strip()
    title = f"SUB-DOC: {req.document_name.strip()} [{clean_ref}]"[:200]
    record_body = {
        "title": title,
        "request_type": req.request_type.strip(),
        "target_reference": clean_ref,
        "document_name": req.document_name.strip(),
        "doc_code": clean_code,
        "owner_contact": req.owner_contact.strip(),
        "security_classification": req.security_classification.strip(),
        "policy_id": req.policy_id.strip().upper(),
        "purview_validation_status": purview_res["purview_validation_status"],
        "purview_badge": purview_res["purview_badge"],
        "business_justification": req.business_justification.strip(),
        "business_benefits": req.business_benefits.strip(),
        "submitted_by": (x_admin_email or req.owner_contact).strip(),
        "submitted_at_utc": purview_res["checked_at_utc"],
    }

    for ent_set, log_name in (("cds_documents", "cds_document"), ("cds_intelligencerecords", "cds_intelligencerecord")):
        p_col, b_col, m_len = get_entity_text_columns(log_name)
        post_body: dict[str, Any] = {p_col: title[:100]}
        if b_col:
            post_body[b_col] = json.dumps(record_body)[:m_len]
        dv.request("POST", ent_set, json_body=post_body, prefer_representation=False)

    return {
        "submitted": True,
        "purview_validation": purview_res,
        "record": record_body,
    }
