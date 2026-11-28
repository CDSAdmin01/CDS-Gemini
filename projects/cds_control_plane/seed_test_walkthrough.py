import argparse
from datetime import datetime, timedelta, timezone
from typing import Any
from app.iad_engine import persist_visitor_to_dynamics_crm
from app.services.dataverse import DataverseService

dv = DataverseService()

TEST_EMAIL = "pierre@cleardatasolutionsinc.net"
TEST_NAME = "Pierre Godard"
TEST_COMPANY = "Clear Data Solutions Inc."
TEST_TITLE = "Founder & Principal Architect"


def upsert_record(entity_set: str, filter_expr: str, id_field: str, payload: dict[str, Any]) -> str:
    found = (
        dv.request("GET", f"{entity_set}?$filter={filter_expr}&$select={id_field}", prefer_representation=False)
        .json()
        .get("value", [])
    )
    if found:
        rec_id = found[0][id_field]
        dv.request("PATCH", f"{entity_set}({rec_id})", json_body=payload, prefer_representation=False)
        return rec_id
    resp = dv.request("POST", entity_set, json_body=payload)
    if not resp.ok:
        raise RuntimeError(f"Failed creating record in {entity_set}: {resp.status_code} {resp.text}")
    return resp.json()[id_field]


def cleanup_walkthrough_data() -> None:
    print(f"=== Cleaning up walkthrough test records for {TEST_EMAIL} ===")
    # 1. Remove TRIAL-DEMO* records
    provs = (
        dv.request(
            "GET",
            "cds_environment_provisions?$filter=startswith(cds_name,'TRIAL-DEMO')&$select=cds_environment_provisionid,cds_name",
            prefer_representation=False,
        )
        .json()
        .get("value", [])
    )
    for p in provs:
        dv.request("DELETE", f"cds_environment_provisions({p['cds_environment_provisionid']})", prefer_representation=False)
        print(f"  [DELETED] Provision {p['cds_name']}")

    # 2. Remove walkthrough intent signals
    sigs = (
        dv.request(
            "GET",
            "cds_intent_signals?$filter=startswith(cds_name,'walkthrough-')&$select=cds_intent_signalid,cds_name",
            prefer_representation=False,
        )
        .json()
        .get("value", [])
    )
    for s in sigs:
        dv.request("DELETE", f"cds_intent_signals({s['cds_intent_signalid']})", prefer_representation=False)
        print(f"  [DELETED] Signal {s['cds_name']}")

    print("=== Cleanup Complete! Production Dataverse tables are clean. ===")


def ensure_acv_max_value() -> None:
    """Ensure cds_annual_contract_value_usd allows up to $100,000,000 in Dataverse metadata."""
    path = "EntityDefinitions(LogicalName='cds_environment_provision')/Attributes(LogicalName='cds_annual_contract_value_usd')"
    meta_r = dv.request("GET", path, prefer_representation=False)
    if meta_r.ok:
        meta_obj = meta_r.json()
        if (meta_obj.get("MaxValue") or 0) < 100000000:
            meta_obj["MaxValue"] = 100000000
            dv.request("PUT", path, json_body=meta_obj, prefer_representation=False)
            dv.request("POST", "PublishAllXml", json_body={}, prefer_representation=False)
            print("  [SCHEMA] Updated cds_annual_contract_value_usd MaxValue -> 100,000,000")


def seed_walkthrough_data() -> None:
    ensure_acv_max_value()
    print(f"=== Seeding Walkthrough Test Data for {TEST_NAME} <{TEST_EMAIL}> ===")
    now_utc = datetime.now(timezone.utc)
    start_iso = now_utc.strftime("%Y-%m-%d")
    convert_iso = (now_utc + timedelta(days=14)).strftime("%Y-%m-%d")

    # 1. Ensure CRM Lead/Contact exists for Pierre
    crm_res = persist_visitor_to_dynamics_crm(
        full_name=TEST_NAME,
        email=TEST_EMAIL,
        company=TEST_COMPANY,
        job_title=TEST_TITLE,
        cta_source="End-to-End Walkthrough Verification",
        interest_notes="Full Control Plane Walkthrough: Databricks DW + Azure Fabric DW + I-A-D Telemetry",
        utm_source="internal_walkthrough",
        utm_medium="qa_verification",
        utm_campaign="pre_production_signoff",
    )
    lead_id = crm_res.get("lead_id") or ""
    print(f"  [CRM] Status={crm_res.get('crm_status')} | LeadID={lead_id or 'N/A'}")

    # 2. Seed Two Realistic Governed Trial Provisions under pierre@cleardatasolutionsinc.net
    trials = [
        {
            "cds_name": "TRIAL-DEMO8801",
            "cds_product_sku": "CDS-DBX-LAKEHOUSE-V1",
            "cds_product_name": "Databricks Lakehouse & Unity Catalog DW",
            "cds_visitor_name": TEST_NAME,
            "cds_visitor_email": TEST_EMAIL,
            "cds_visitor_company": TEST_COMPANY,
            "cds_compute_ownership_mode": "BYOC_DELTA_SHARE",
            "cds_client_workspace_or_sub_id": "azure:eastus2:unity-metastore-cds-prod-01",
            "cds_written_auth_granted": False,
            "cds_auto_convert_accepted": True,
            "cds_trial_status": "ACTIVE_TRIAL",
            "cds_trial_start_iso": start_iso,
            "cds_auto_convert_date_iso": convert_iso,
            "cds_annual_contract_value_usd": 54000,
            "cds_scale_factor": "1.5x",
            "cds_target_cloud_label": "Multi-Cloud (Azure Databricks / AWS / GCP)",
            "cds_delta_share_recipient_token": "iad-share://cds-dbx-lakehouse-v1/8801demo9f4c2a1b",
            "cds_crm_lead_id": lead_id,
        },
        {
            "cds_name": "TRIAL-DEMO8802",
            "cds_product_sku": "CDS-AZ-FABRIC-DW-V1",
            "cds_product_name": "Azure Enterprise DW (Microsoft Fabric / Synapse / SQL Server)",
            "cds_visitor_name": TEST_NAME,
            "cds_visitor_email": TEST_EMAIL,
            "cds_visitor_company": TEST_COMPANY,
            "cds_compute_ownership_mode": "CLIENT_SUBSCRIPTION_MANAGED",
            "cds_client_workspace_or_sub_id": "sub:8f3a91c2-4410-4b9e-91a4-b2c100008802",
            "cds_written_auth_granted": True,
            "cds_auto_convert_accepted": True,
            "cds_trial_status": "ACTIVE_TRIAL",
            "cds_trial_start_iso": start_iso,
            "cds_auto_convert_date_iso": convert_iso,
            "cds_annual_contract_value_usd": 48000,
            "cds_scale_factor": "1.0x",
            "cds_target_cloud_label": "Microsoft Azure (Fabric / Synapse / Purview)",
            "cds_delta_share_recipient_token": "iad-share://cds-az-fabric-dw-v1/8802demo7e1d3c9a",
            "cds_crm_lead_id": lead_id,
        },
    ]

    for t in trials:
        rec_id = upsert_record(
            "cds_environment_provisions",
            f"cds_name eq '{t['cds_name']}'",
            "cds_environment_provisionid",
            t,
        )
        print(f"  [PROVISIONED] {t['cds_name']} -> {t['cds_product_name']} (ID={rec_id})")

    # 3. Seed Walkthrough Intent Signals across UTM channels
    signals = [
        {
            "cds_name": "walkthrough-sig-01",
            "cds_signal_type": 715000001,
            "cds_session_hash": "walkthrough8801sessionhash000001",
            "cds_cta_source": "Walkthrough: Advisor Evaluation",
            "cds_visitor_email": TEST_EMAIL,
            "cds_visitor_company": TEST_COMPANY,
            "cds_utm_source": "linkedin",
            "cds_utm_medium": "social",
            "cds_utm_campaign": "iad_vs_iac_launch",
            "cds_crm_lead_id": lead_id,
            "cds_referral_detail": "CEO & CISO Walkthrough: Databricks DW ($54,000/yr) selected on 4.2M-row PII workload",
        },
        {
            "cds_name": "walkthrough-sig-02",
            "cds_signal_type": 715000002,
            "cds_session_hash": "walkthrough8802sessionhash000002",
            "cds_cta_source": "Walkthrough: Trial Provisioned (TRIAL-DEMO8802)",
            "cds_visitor_email": TEST_EMAIL,
            "cds_visitor_company": TEST_COMPANY,
            "cds_utm_source": "azure_cosell",
            "cds_utm_medium": "field",
            "cds_utm_campaign": "fabric_synapse_q4",
            "cds_crm_lead_id": lead_id,
            "cds_referral_detail": "Client Subscription Managed (Written Auth Verified) | ACV $48,000/yr",
        },
    ]

    for s in signals:
        upsert_record("cds_intent_signals", f"cds_name eq '{s['cds_name']}'", "cds_intent_signalid", s)
        print(f"  [SIGNAL] {s['cds_name']} ({s['cds_utm_source']} / {s['cds_utm_campaign']})")

    print("\n=== Walkthrough Test Data Ready! ===")
    print("Next Steps:")
    print(f"  1. Open http://127.0.0.1:8000/ui and verify with {TEST_EMAIL}")
    print("  2. Click '✓ My Trials & Results' in the top bar to inspect TRIAL-DEMO8801 & TRIAL-DEMO8802")
    print("  3. Open http://127.0.0.1:8000/admin to test 'Mark Paid' / 'Cancel Trial' operator controls")
    print("  4. When ready for production, run: python seed_test_walkthrough.py --cleanup")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed or clean up end-to-end walkthrough test records.")
    parser.add_argument("--cleanup", action="store_true", help="Remove all TRIAL-DEMO* and walkthrough-* test records.")
    args = parser.parse_args()
    if args.cleanup:
        cleanup_walkthrough_data()
    else:
        seed_walkthrough_data()
