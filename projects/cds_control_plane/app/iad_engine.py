import hashlib
import json
from typing import Any, Optional
from app.services.dataverse import DataverseService

dv = DataverseService()

DEFAULT_IAD_FALLBACKS: dict[str, list[dict[str, Any]]] = {
    "referral_sources": [
        {"code": 715000000, "slug": "azure-marketplace", "label": "Microsoft / Azure Marketplace"},
        {"code": 715000001, "slug": "databricks-partner", "label": "Databricks Partner / Field Team"},
        {"code": 715000002, "slug": "linkedin-social", "label": "LinkedIn / Executive Social"},
        {"code": 715000003, "slug": "conference-event", "label": "Industry Conference / Event"},
        {"code": 715000004, "slug": "peer-referral", "label": "Peer / Colleague Referral"},
        {"code": 715000005, "slug": "organic-search", "label": "Organic Search / Web"},
        {"code": 715000006, "slug": "direct-outbound", "label": "Direct / Outbound Outreach"},
    ],
    "cloud_targets": [
        {
            "code": 715000001,
            "slug": "aws",
            "label": "Amazon Web Services (AWS Databricks / Redshift / S3 / Lake Formation)",
            "delivery_note": "Unity Catalog cross-account Delta Sharing, AWS Direct Connect private link & AWS KMS encryption.",
        },
        {
            "code": 715000002,
            "slug": "gcp",
            "label": "Google Cloud Platform (GCP Databricks / BigQuery / Cloud Interconnect)",
            "delivery_note": "Unity Catalog open Delta Sharing & BigQuery Omni governed tables over dedicated Cloud Interconnect.",
        },
        {
            "code": 715000000,
            "slug": "azure",
            "label": "Microsoft Azure (Databricks / Fabric / Synapse / Purview)",
            "delivery_note": "Zero-copy Delta Sharing over ExpressRoute / Private Link with Entra ID & Purview lineage sync.",
        },
        {
            "code": 715000003,
            "slug": "snowflake",
            "label": "Snowflake Multi-Cloud (AWS / GCP / Azure)",
            "delivery_note": "Governed Iceberg / Delta Uniform share with column-level masking policies.",
        },
        {
            "code": 715000004,
            "slug": "hybrid",
            "label": "Hybrid / On-Prem Federation (Oracle / IBM / Multi-Cloud Networking)",
            "delivery_note": "Zero-trust SD-WAN / BGP interconnect bridging Oracle, IBM Db2 & on-prem servers with cloud lakehouses.",
        },
    ],
}


def load_iad_domain(domain: str) -> list[dict[str, Any]]:
    """Load active IaD configuration entries from Dataverse cds_iad_configs, falling back gracefully if unseeded."""
    try:
        resp = dv.request(
            "GET",
            f"cds_iad_configs?$filter=cds_domain eq '{domain}' and cds_is_active eq true"
            "&$orderby=cds_display_order asc,cds_name asc"
            "&$select=cds_name,cds_domain,cds_label,cds_numeric_code,cds_payload_json,cds_display_order",
            prefer_representation=False,
        )
        if resp.ok:
            rows = resp.json().get("value", [])
            if rows:
                parsed: list[dict[str, Any]] = []
                for r in rows:
                    extra: dict[str, Any] = {}
                    raw_json = r.get("cds_payload_json")
                    if raw_json:
                        try:
                            val = json.loads(raw_json)
                            if isinstance(val, dict):
                                extra = val
                        except Exception:
                            pass
                    entry = {
                        "key": r["cds_name"],
                        "slug": extra.get("slug") or r["cds_name"],
                        "label": r.get("cds_label") or r["cds_name"],
                        "code": r.get("cds_numeric_code"),
                        **extra,
                    }
                    parsed.append(entry)
                return parsed
    except Exception:
        pass
    return DEFAULT_IAD_FALLBACKS.get(domain, [])


def get_iad_singleton(key: str, default: dict[str, Any]) -> dict[str, Any]:
    """Fetch a single IaD policy/config JSON object by cds_name."""
    try:
        resp = dv.request(
            "GET",
            f"cds_iad_configs?$filter=cds_name eq '{key}' and cds_is_active eq true"
            "&$select=cds_name,cds_label,cds_payload_json",
            prefer_representation=False,
        )
        if resp.ok:
            rows = resp.json().get("value", [])
            if rows:
                raw = rows[0].get("cds_payload_json")
                if raw:
                    data = json.loads(raw)
                    if isinstance(data, dict):
                        return {**default, **data}
    except Exception:
        pass
    return default


def persist_visitor_to_dynamics_crm(
    *,
    full_name: str,
    email: str,
    company: str,
    job_title: Optional[str] = None,
    phone: Optional[str] = None,
    cta_source: str = "CTA Gate",
    interest_notes: Optional[str] = None,
    utm_source: Optional[str] = None,
    utm_medium: Optional[str] = None,
    utm_campaign: Optional[str] = None,
    referrer_url: Optional[str] = None,
) -> dict[str, Any]:
    """
    Upsert visitor into Dynamics 365 CRM (`leads` and `contacts`) so every CTA click,
    Continue button press, and Release Alert signup is persisted as a tracked CRM record.
    """
    clean_email = email.strip().lower()
    parts = full_name.strip().split()
    first_name = parts[0] if parts else "Prospective"
    last_name = " ".join(parts[1:]) if len(parts) > 1 else "Visitor"

    utm_summary = " | ".join(
        x for x in [
            f"CTA: {cta_source}",
            f"UTM Source: {utm_source}" if utm_source else None,
            f"UTM Medium: {utm_medium}" if utm_medium else None,
            f"UTM Campaign: {utm_campaign}" if utm_campaign else None,
            f"Referrer: {referrer_url}" if referrer_url else None,
            f"Notes: {interest_notes}" if interest_notes else None,
        ] if x
    )

    lead_id: Optional[str] = None
    contact_id: Optional[str] = None
    crm_status = "logged_signal_only"

    # 1. Upsert Dynamics 365 Lead (if Sales Lead table is active in environment)
    try:
        esc_email = clean_email.replace("'", "''")
        found_leads = dv.request(
            "GET",
            f"leads?$filter=emailaddress1 eq '{esc_email}'&$select=leadid,description",
            prefer_representation=False,
        )
        lead_payload: dict[str, Any] = {
            "subject": f"[{cta_source}] {company} — {full_name}"[:300],
            "firstname": first_name[:50],
            "lastname": last_name[:50],
            "fullname": full_name[:160],
            "companyname": company[:100],
            "emailaddress1": clean_email[:100],
            "jobtitle": (job_title or "")[:100],
            "telephone1": (phone or "")[:50],
            "description": utm_summary[:2000],
        }
        if found_leads.ok and found_leads.json().get("value"):
            lead_id = found_leads.json()["value"][0]["leadid"]
            prev_desc = found_leads.json()["value"][0].get("description") or ""
            lead_payload["description"] = f"{utm_summary}\n---\n{prev_desc}"[:2000]
            dv.request("PATCH", f"leads({lead_id})", json_body=lead_payload, prefer_representation=False)
            crm_status = "updated_d365_lead"
        else:
            created = dv.request("POST", "leads", json_body=lead_payload)
            if created.ok:
                lead_id = created.json().get("leadid")
                crm_status = "created_d365_lead"
    except Exception:
        pass

    # 2. Also upsert Dataverse Contact (works even in Dataverse-only environments without Dynamics 365 Sales)
    try:
        esc_email = clean_email.replace("'", "''")
        found_contacts = dv.request(
            "GET",
            f"contacts?$filter=emailaddress1 eq '{esc_email}'&$select=contactid,description",
            prefer_representation=False,
        )
        contact_payload: dict[str, Any] = {
            "firstname": first_name[:50],
            "lastname": last_name[:50],
            "emailaddress1": clean_email[:100],
            "jobtitle": (job_title or "")[:100],
            "telephone1": (phone or "")[:50],
            "description": f"Company: {company} | {utm_summary}"[:2000],
        }
        if found_contacts.ok and found_contacts.json().get("value"):
            contact_id = found_contacts.json()["value"][0]["contactid"]
            dv.request("PATCH", f"contacts({contact_id})", json_body=contact_payload, prefer_representation=False)
            if crm_status == "logged_signal_only":
                crm_status = "updated_dataverse_contact"
        else:
            c_created = dv.request("POST", "contacts", json_body=contact_payload)
            if c_created.ok:
                contact_id = c_created.json().get("contactid")
                if crm_status == "logged_signal_only":
                    crm_status = "created_dataverse_contact"
    except Exception:
        pass

    token_hash = hashlib.sha256(f"{clean_email}:{company}".encode("utf-8")).hexdigest()[:24]
    return {
        "crm_status": crm_status,
        "lead_id": lead_id,
        "contact_id": contact_id,
        "visitor_token": f"VIS-{token_hash.upper()}",
    }
