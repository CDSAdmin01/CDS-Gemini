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


_ENTITY_TEXT_META_CACHE: dict[str, tuple[str, str | None, int]] = {}


def get_entity_text_columns(logical_name: str) -> tuple[str, str | None, int]:
    """Return (primary_name_attr, best_memo_or_text_attr, max_len) prioritizing true Memo attributes."""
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

            preferred_names = [
                "cds_description",
                "cds_payload_json",
                "cds_details",
                "cds_body",
                "cds_content",
                "cds_notes",
                "cds_summary",
            ]
            # 1) Always prefer a true Memo (multi-line text) column first!
            for pref in preferred_names:
                if pref in memos:
                    memo_col = pref
                    max_len = 50000
                    break
            if not memo_col and memos:
                memo_col = memos[0]
                max_len = 50000

            # 2) Fallback to String column with conservative 100-char cap if no Memo column exists
            if not memo_col and strings:
                for pref in preferred_names:
                    if pref in strings:
                        memo_col = pref
                        break
                if not memo_col:
                    memo_col = strings[0]
                max_len = 100
    except Exception:
        pass
    _ENTITY_TEXT_META_CACHE[logical_name] = (primary, memo_col, max_len)
    return primary, memo_col, max_len


def upsert_doc_record(entity_set: str, logical_name: str, id_field: str, title: str, payload: dict[str, Any]) -> None:
    primary_attr, body_col, max_len = get_entity_text_columns(logical_name)
    esc = title.replace("'", "''")
    q = quote(f"{primary_attr} eq '{esc}'", safe="= '()")
    found = (
        dv.request("GET", f"{entity_set}?$filter={q}&$select={id_field}", prefer_representation=False)
        .json()
        .get("value", [])
    )
    body: dict[str, Any] = {primary_attr: title[:100]}
    if body_col:
        body[body_col] = json.dumps(payload)[:max_len]
    if found:
        dv.request("PATCH", f"{entity_set}({found[0][id_field]})", json_body=body, prefer_representation=False)
    else:
        dv.request("POST", entity_set, json_body=body, prefer_representation=False)


def main() -> None:
    print("=== Seeding 3-Table Document Governance & Purview Validation Gate ===")

    # -------------------------------------------------------------------------
    # TABLE 1: DOCUMENTS LIST (`documents_list`) — Available Document Inventory
    # -------------------------------------------------------------------------
    documents_inventory = [
        {
            "cfg_name": "doc_inv_arch_blueprint_v2",
            "doc_code": "DOC-ARCH-BP-V2",
            "document_name": "Architecture Blueprint v2",
            "template_type": "Standard Template",
            "owner_contact": "Enterprise Architecture Board (arch-gov@cleardatasolutionsinc.net)",
            "security_classification": "Confidential \\ Architecture & Lineage",
            "policy_id": "INFO-SEC-A1",
            "purview_rules": ["Lineage Defined", "Target Engine Declared", "Zero-Public-Endpoint"],
            "template_markdown": (
                "# Architecture Blueprint v2 (DOC-ARCH-BP-V2)\n"
                "- **Owner / Point of Contact:** <Enter Lead Architect Email>\n"
                "- **Security Classification:** Confidential \\ Architecture & Lineage\n"
                "- **Assigned Governance Policy ID:** INFO-SEC-A1\n"
                "- **Business Justification:** <Explain why this architecture is required>\n"
                "- **Business Benefits & ROI:** <Quantify cost savings, SLA, or revenue impact>\n"
                "- **Data Lineage & Runtime Engine:** <Specify Bronze -> Silver -> Gold flow & Unity Catalog / Fabric target>\n"
            ),
        },
        {
            "cfg_name": "doc_inv_gl_budget_approval",
            "doc_code": "DOC-GL-CAPEX-01",
            "document_name": "GL Capital Budgeting Approval",
            "template_type": "Standard Template",
            "owner_contact": "FP&A / Controller (finops@cleardatasolutionsinc.net)",
            "security_classification": "Internal \\ Financial Controls",
            "policy_id": "FINOPS-GL-02",
            "purview_rules": ["GL Cost Center Valid", "Gross Margin >= 65%", "Budget Cap Signed"],
            "template_markdown": (
                "# GL Capital Budgeting Approval (DOC-GL-CAPEX-01)\n"
                "- **Owner / Cost Center Approver:** <Enter FP&A / Cost Center Owner>\n"
                "- **GL Cost Center:** CC-4100-DATA-PRODUCTS\n"
                "- **Assigned Governance Policy ID:** FINOPS-GL-02\n"
                "- **Business Justification:** <Detail capital / operational spend justification>\n"
                "- **Business Benefits:** <Detail 3-year payback & margin contribution>\n"
            ),
        },
        {
            "cfg_name": "doc_inv_dlp_sensitivity_v11",
            "doc_code": "DOC-PURVIEW-DLP-V11",
            "document_name": "DLP sensitivity rules v1.1",
            "template_type": "Standard Template",
            "owner_contact": "CISO / Information Protection (infosec@cleardatasolutionsinc.net)",
            "security_classification": "Highly Confidential \\ Purview DLP",
            "policy_id": "PURVIEW-DLP-01",
            "purview_rules": ["No Unmasked PII/SSN", "Sensitivity Label Applied", "CMEK / Encryption at Rest"],
            "template_markdown": (
                "# Microsoft Purview DLP Sensitivity Rules v1.1 (DOC-PURVIEW-DLP-V11)\n"
                "- **Security & Privacy Owner:** <Enter InfoSec Officer Email>\n"
                "- **Security Classification:** Highly Confidential \\ Purview DLP\n"
                "- **Assigned Governance Policy ID:** PURVIEW-DLP-01\n"
                "- **PII / PHI Masking Controls:** <Confirm SHA-256 / Unity Catalog column masks & zero raw PII egress>\n"
                "- **Business Justification & Compliance Scope:** <NERC-CIP / SOC2 / HIPAA / ISO 42001>\n"
            ),
        },
        {
            "cfg_name": "doc_inv_dbx_dw_justification",
            "doc_code": "DOC-DBX-DW-JUST-01",
            "document_name": "Databricks DW Justification & Unity Catalog Spec",
            "template_type": "Request Template",
            "owner_contact": "Data Platform Engineering (databricks-ops@cleardatasolutionsinc.net)",
            "security_classification": "Confidential \\ Enterprise Regulated",
            "policy_id": "INFO-SEC-A1",
            "purview_rules": ["Unity Catalog Metastore Bound", "BYOC Delta Share Verified", "Hard DBU Cap"],
            "template_markdown": (
                "# New Databricks DW Justification & Unity Catalog Spec (DOC-DBX-DW-JUST-01)\n"
                "- **Workload Owner / Point of Contact:** <Enter Data Engineering Lead>\n"
                "- **Assigned Governance Policy ID:** INFO-SEC-A1\n"
                "- **Business Justification:** <Why a new Databricks DW / Lakehouse catalog is needed>\n"
                "- **Business Benefits:** <Quantified query speedup, build-vs-buy savings & FinOps DBU cap>\n"
                "- **Security & Purview Gate Details:** <Unity Catalog metastore ID, PII column masks, BYOC Delta Share>\n"
            ),
        },
        {
            "cfg_name": "doc_inv_client_onboarding_checklist",
            "doc_code": "DOC-ONBOARD-CLIENT-01",
            "document_name": "Client Onboarding & Data Intake Checklist",
            "template_type": "Request Template",
            "owner_contact": "Client Delivery & Governance Office (onboarding@cleardatasolutionsinc.net)",
            "security_classification": "Confidential \\ Client PII & Contracts",
            "policy_id": "NERC-CIP-007",
            "purview_rules": ["Client BYOC / Written Auth Verified", "Schema Contract Registered", "PII Redaction Confirmed"],
            "template_markdown": (
                "# Onboarding New Client & Data Files Checklist (DOC-ONBOARD-CLIENT-01)\n"
                "- **Engagement Owner / Point of Contact:** <Enter Delivery Lead>\n"
                "- **Assigned Governance Policy ID:** NERC-CIP-007\n"
                "- **Business Justification:** <Client contract / trial scope & ingested dataset summary>\n"
                "- **Business Benefits:** <Time-to-onboard reduction & contracted ARR>\n"
                "- **Security & Data Intake Controls:** <Zero raw PII ingestion, Delta Share recipient token, 7-yr audit>\n"
            ),
        },
        {
            "cfg_name": "doc_inv_infra_vm_onprem_spec",
            "doc_code": "DOC-INFRA-HARDEN-01",
            "document_name": "VM & On-Prem Server Security Hardening Dossier",
            "template_type": "Request Template",
            "owner_contact": "Hybrid Infrastructure & Networking (infra-sec@cleardatasolutionsinc.net)",
            "security_classification": "Restricted \\ Infrastructure Perimeter",
            "policy_id": "INFO-SEC-A1",
            "purview_rules": ["Zero-Trust Private Link / ExpressRoute", "CIS Hardening Baseline", "Backup & DR SLA"],
            "template_markdown": (
                "# New VM / On-Prem Server Security Hardening Dossier (DOC-INFRA-HARDEN-01)\n"
                "- **Infrastructure Owner / Point of Contact:** <Enter Systems Architect>\n"
                "- **Assigned Governance Policy ID:** INFO-SEC-A1\n"
                "- **Business Justification:** <Compute / on-prem workload requirement>\n"
                "- **Business Benefits:** <Availability SLA, latency reduction & TCO efficiency>\n"
                "- **Security & Network Isolation:** <Private subnet, BGP/SD-WAN zero-trust perimeter, Purview scanner agent>\n"
            ),
        },
        {
            "cfg_name": "doc_inv_pbi_dashboard_spec",
            "doc_code": "DOC-PBI-SEMANTIC-01",
            "document_name": "Power BI Semantic Model & Row-Level Security Spec",
            "template_type": "Request Template",
            "owner_contact": "BI & Executive Analytics Lead (bi-gov@cleardatasolutionsinc.net)",
            "security_classification": "Internal \\ Executive Reporting",
            "policy_id": "PURVIEW-DLP-01",
            "purview_rules": ["Row-Level Security (RLS) Configured", "Certified Gold Dataset Source", "Sensitivity Label Inherited"],
            "template_markdown": (
                "# New Power BI Dashboard & Semantic Model Spec (DOC-PBI-SEMANTIC-01)\n"
                "- **BI Product Owner:** <Enter Analytics Lead>\n"
                "- **Assigned Governance Policy ID:** PURVIEW-DLP-01\n"
                "- **Business Justification:** <Executive KPIs & decision workflow supported>\n"
                "- **Business Benefits:** <Eliminated manual spreadsheet reporting hours>\n"
                "- **Purview & RLS Security:** <Entra ID RLS roles + inherited Purview sensitivity labels>\n"
            ),
        },
    ]

    for idx, doc in enumerate(documents_inventory, start=1):
        upsert_iad(
            doc["cfg_name"],
            "documents_list",
            doc["document_name"],
            idx,
            doc,
        )
    print(f"  [TABLE 1] Seeded {len(documents_inventory)} standard & request documents in `documents_list`.")

    # -------------------------------------------------------------------------
    # TABLE 2: NEW REQUEST REQUIRED DOCUMENT(S) LIST (`request_required_docs`)
    # -------------------------------------------------------------------------
    request_rules = [
        {
            "cfg_name": "req_rule_new_databricks_dw",
            "request_type": "New Databricks DW",
            "slug": "new-databricks-dw",
            "required_doc_codes": ["DOC-DBX-DW-JUST-01", "DOC-ARCH-BP-V2", "DOC-PURVIEW-DLP-V11"],
            "default_owner": "VP Data & Analytics / Enterprise Architect",
            "security_classification": "Confidential \\ Enterprise Regulated",
            "assigned_policy_id": "INFO-SEC-A1",
            "flow_automation": [
                "1. Checklist Gen (Auto-detect missing Databricks DW & Purview DLP templates)",
                "2. User Upload / Authoring with Ownership & Security Classification",
                "3. Purview Policy Gate Validation (Check INFO-SEC-A1 & Unity Catalog PII masks)",
                "4. Approved for Provisioning (Unlock BYOC Delta Share & DBU FinOps Cap)",
            ],
        },
        {
            "cfg_name": "req_rule_pbi_dashboard",
            "request_type": "PBI Dashboard",
            "slug": "pbi-dashboard",
            "required_doc_codes": ["DOC-PBI-SEMANTIC-01", "DOC-PURVIEW-DLP-V11"],
            "default_owner": "BI & Executive Analytics Lead",
            "security_classification": "Internal \\ Executive Reporting",
            "assigned_policy_id": "PURVIEW-DLP-01",
            "flow_automation": [
                "1. Checklist Gen (Verify Semantic Model & RLS Spec)",
                "2. User Upload & Sensitivity Label Inheritance Check",
                "3. Purview Policy Gate Validation (Confirm Gold Dataset Lineage & RLS)",
                "4. Approved for Provisioning (Publish Certified Power BI Workspace)",
            ],
        },
        {
            "cfg_name": "req_rule_onboarding_client_files",
            "request_type": "Onboarding New Client and Data files",
            "slug": "onboarding-client-data",
            "required_doc_codes": ["DOC-ONBOARD-CLIENT-01", "DOC-PURVIEW-DLP-V11", "DOC-GL-CAPEX-01"],
            "default_owner": "Client Delivery & Governance Office",
            "security_classification": "Confidential \\ Client PII & Contracts",
            "assigned_policy_id": "NERC-CIP-007",
            "flow_automation": [
                "1. Checklist Gen (Require Client Onboarding Checklist + DLP + GL Approval)",
                "2. User Upload & Client BYOC / Written Authorization Verification",
                "3. Purview Policy Gate Validation (Scan incoming schema for unmasked PII/PHI)",
                "4. Approved for Provisioning (Activate 14-Day Governed Trial & CRM Sync)",
            ],
        },
        {
            "cfg_name": "req_rule_new_vm",
            "request_type": "New VM",
            "slug": "new-vm",
            "required_doc_codes": ["DOC-INFRA-HARDEN-01", "DOC-GL-CAPEX-01"],
            "default_owner": "Cloud Infrastructure & FinOps Lead",
            "security_classification": "Restricted \\ Infrastructure Perimeter",
            "assigned_policy_id": "INFO-SEC-A1",
            "flow_automation": [
                "1. Checklist Gen (Require VM Hardening Dossier & GL Cost Center Approval)",
                "2. User Upload & Private VNet / Subnet Validation",
                "3. Purview Policy Gate Validation (Verify Purview Scanner & Encryption)",
                "4. Approved for Provisioning (Deploy Client-Funded VM & Cost Alert)",
            ],
        },
        {
            "cfg_name": "req_rule_new_onprem_server",
            "request_type": "New On-Prem Server",
            "slug": "new-on-prem-server",
            "required_doc_codes": ["DOC-INFRA-HARDEN-01", "DOC-ARCH-BP-V2", "DOC-GL-CAPEX-01"],
            "default_owner": "Hybrid Infrastructure & Networking Lead",
            "security_classification": "Restricted \\ Infrastructure Perimeter",
            "assigned_policy_id": "NERC-CIP-007",
            "flow_automation": [
                "1. Checklist Gen (Require On-Prem Hardening, Architecture Blueprint & GL CapEx)",
                "2. User Upload & Zero-Trust SD-WAN / ExpressRoute Verification",
                "3. Purview Policy Gate Validation (Verify NERC-CIP-007 & Hybrid Data Map)",
                "4. Approved for Provisioning (Release Hardware & Hybrid Gateway Config)",
            ],
        },
        {
            "cfg_name": "req_rule_catalog_solution_asset",
            "request_type": "New Catalog Solution / Asset",
            "slug": "catalog-solution-asset",
            "required_doc_codes": ["DOC-ARCH-BP-V2", "DOC-GL-CAPEX-01", "DOC-PURVIEW-DLP-V11"],
            "default_owner": "Platform Admin & Product Owner",
            "security_classification": "Confidential \\ Enterprise Regulated",
            "assigned_policy_id": "INFO-SEC-A1",
            "flow_automation": [
                "1. Checklist Gen (Require Architecture Blueprint, GL Approval & DLP Rules)",
                "2. User Upload & Supporting Documentation (Justification + Benefits)",
                "3. Purview Policy Gate Validation (Verify Policy ID & Cost Roll-Up)",
                "4. Approved for Provisioning (Commit to `cds_solutions` & `cds_assets`)",
            ],
        },
    ]

    for idx, rule in enumerate(request_rules, start=1):
        upsert_iad(
            rule["cfg_name"],
            "request_required_docs",
            rule["request_type"],
            idx,
            rule,
        )
        upsert_doc_record(
            "cds_requirements",
            "cds_requirement",
            "cds_requirementid",
            f"REQ-GATE: {rule['request_type']} ({rule['assigned_policy_id']})",
            rule,
        )
    print(f"  [TABLE 2] Seeded {len(request_rules)} request requirement rules in `request_required_docs` & `cds_requirements`.")

    # -------------------------------------------------------------------------
    # TABLE 3: SUBMITTED & VERIFIED REQUEST DOCUMENTS (`submitted_request_docs`)
    # -------------------------------------------------------------------------
    seeded_submissions = [
        {
            "title": "SUB-DOC: GL Cost Center Approval.pdf [SOL-GRID-SCADA-01]",
            "request_type": "New Catalog Solution / Asset",
            "target_reference": "SOL-GRID-SCADA-01",
            "document_name": "GL Cost Center Approval.pdf",
            "doc_code": "DOC-GL-CAPEX-01",
            "owner_contact": "pierre@cleardatasolutionsinc.net",
            "security_classification": "Internal \\ Financial Controls",
            "policy_id": "FINOPS-GL-02",
            "purview_validation_status": "VERIFIED_COMPLIANT",
            "purview_badge": "Purview Compliant (No PII / Valid GL Cost Center CC-4100)",
            "business_justification": "Approved annual operating budget ($12,300/yr) and GL cost center CC-4100-ENERGY-DATA for Grid SCADA Telemetry.",
            "business_benefits": "Supports $54,000/yr recurring subscription with 77.2% gross margin and automated Dynamics 365 accounting feed.",
        },
        {
            "title": "SUB-DOC: SCADA Schema Blueprint.json [SOL-GRID-SCADA-01]",
            "request_type": "New Databricks DW",
            "target_reference": "SOL-GRID-SCADA-01",
            "document_name": "SCADA Schema Blueprint.json",
            "doc_code": "DOC-ARCH-BP-V2",
            "owner_contact": "pierre@cleardatasolutionsinc.net",
            "security_classification": "Confidential \\ Enterprise Regulated",
            "policy_id": "INFO-SEC-A1",
            "purview_validation_status": "VERIFIED_COMPLIANT",
            "purview_badge": "Verified Policy: INFO-SEC-A1 (SHA-256 Meter Masking Active)",
            "business_justification": "Defines Bronze-to-Gold Unity Catalog lineage and NERC-CIP-007 column masking for substation feeder telemetry.",
            "business_benefits": "Zero unmasked PII egress via BYOC Delta Sharing and 70% faster outage triage.",
        },
    ]

    for sub in seeded_submissions:
        upsert_doc_record("cds_documents", "cds_document", "cds_documentid", sub["title"], sub)
        upsert_doc_record("cds_intelligencerecords", "cds_intelligencerecord", "cds_intelligencerecordid", sub["title"], sub)
    print(f"  [TABLE 3] Seeded {len(seeded_submissions)} Purview-verified submitted documents in `cds_documents`.")
    print("=== 3-Table Document Governance & Purview Validation Gate Seeding Complete! ===")


if __name__ == "__main__":
    main()
