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


def main() -> None:
    print("=== Seeding Campaign Calendar, Response Distribution Lists & RBAC Tabs 9-10 ===")

    # 1. Seed Campaign Calendar Entries (`marketing_calendar`)
    calendar_items = [
        {
            "cfg_name": "mkt_cal_2026_12_02_cfo",
            "event_code": "CAL-2026-12-01",
            "campaign_code": "CAMP-CFO-FINOPS-2026",
            "title": "LinkedIn CFO FinOps & Build-vs-Buy Executive Ad Flight",
            "channel": "LinkedIn Sponsored Content + Executive InMail",
            "scheduled_date": "2026-12-02",
            "end_date": "2026-12-19",
            "owner_email": "pierre@cleardatasolutionsinc.net",
            "budget_usd": 4500,
            "status": "SCHEDULED",
            "target_audience": "Enterprise CFOs, VPs of Finance & FinOps Directors (Utilities, Healthcare, FinServ)",
            "deliverables_notes": "3 carousel cards + interactive CBA simulator UTM link (?utm_campaign=cfo_finops_2026).",
        },
        {
            "cfg_name": "mkt_cal_2026_12_08_purview",
            "event_code": "CAL-2026-12-02",
            "campaign_code": "CAMP-PURVIEW-GATE-2026",
            "title": "Microsoft Co-Sell & Purview Gate Manager Joint Webinar",
            "channel": "Microsoft Azure Marketplace & Partner Co-Sell",
            "scheduled_date": "2026-12-08",
            "end_date": "2026-12-08",
            "owner_email": "pierre@cleardatasolutionsinc.net",
            "budget_usd": 3000,
            "status": "ACTIVE",
            "target_audience": "CISOs, Chief Data Officers & Regulated Compliance Leads",
            "deliverables_notes": "Live walkthrough of Purview Gate Manager DLP checks & 3-Table Document Governance Gate.",
        },
        {
            "cfg_name": "mkt_cal_2026_12_15_iad",
            "event_code": "CAL-2026-12-03",
            "campaign_code": "CAMP-IAD-LAKEHOUSE-2026",
            "title": "Zero-Copy Multi-Cloud I-A-D Architecture Briefing (Fabric / Databricks / Snowflake)",
            "channel": "Partner Field Co-Sell & Outbound Architect Sequence",
            "scheduled_date": "2026-12-15",
            "end_date": "2026-12-30",
            "owner_email": "pierre@cleardatasolutionsinc.net",
            "budget_usd": 3500,
            "status": "DRAFT",
            "target_audience": "VPs of Data Engineering & Enterprise Data Architects",
            "deliverables_notes": "14-day BYOC evaluation offer with $0 CDS infrastructure markup.",
        },
    ]

    for idx, ev in enumerate(calendar_items, start=1):
        upsert_iad(ev["cfg_name"], "marketing_calendar", f"{ev['scheduled_date']} — {ev['title']}", idx, ev)
    print(f"  [CALENDAR] Seeded {len(calendar_items)} Campaign Calendar milestones in `marketing_calendar`.")

    # 2. Seed Campaign Response Distribution Lists (`marketing_distribution_lists`)
    dist_lists = [
        {
            "cfg_name": "mkt_dist_cfo_exec_responders",
            "list_code": "DIST-CFO-EXEC-01",
            "name": "CFO & FinOps Executive Responders",
            "linked_campaign_code": "CAMP-CFO-FINOPS-2026",
            "routing_owner": "pierre@cleardatasolutionsinc.net",
            "auto_sync_rule": "Auto-enroll visitors arriving via utm_campaign=cfo_finops_2026 or downloading CBA ROI PDFs",
            "status": "ACTIVE",
            "members": [
                {
                    "email": "pierre@cleardatasolutionsinc.net",
                    "full_name": "Pierre Godard",
                    "company": "Clear Data Solutions Inc.",
                    "role": "Managing Principal / Evaluator",
                    "response_status": "VERIFIED_CTA_LEAD",
                    "last_interaction": "2026-11-28 — Verified executive profile & modeled 3.8x CBA ROI",
                    "utm_source": "linkedin",
                },
                {
                    "email": "cfo.preview@gridutility-demo.com",
                    "full_name": "Elena Vance",
                    "company": "GridUtility Holdings",
                    "role": "VP Finance & Cloud FinOps",
                    "response_status": "TRIAL_REQUESTED",
                    "last_interaction": "2026-11-29 — Requested 14-day BYOC evaluation ($54,000 ACV)",
                    "utm_source": "linkedin",
                },
            ],
        },
        {
            "cfg_name": "mkt_dist_ciso_purview_responders",
            "list_code": "DIST-CISO-GOV-02",
            "name": "CISO & Microsoft Purview Compliance Responders",
            "linked_campaign_code": "CAMP-PURVIEW-GATE-2026",
            "routing_owner": "pierre@cleardatasolutionsinc.net",
            "auto_sync_rule": "Auto-enroll visitors arriving via utm_campaign=purview_gate_2026 or Enterprise AI Gateway CTAs",
            "status": "ACTIVE",
            "members": [
                {
                    "email": "ciso.preview@regulatedhealth-demo.org",
                    "full_name": "Marcus Chen",
                    "company": "RegulatedHealth Network",
                    "role": "Chief Information Security Officer",
                    "response_status": "VERIFIED_CTA_LEAD",
                    "last_interaction": "2026-11-29 — Reviewed Purview DLP & Zero-PII RAG architecture brief",
                    "utm_source": "azure_cosell",
                },
            ],
        },
        {
            "cfg_name": "mkt_dist_release_subscribers",
            "list_code": "DIST-REL-ALL-03",
            "name": "Public Release & Continuous Updates Subscribers",
            "linked_campaign_code": "ALL_RELEASES",
            "routing_owner": "pierre@cleardatasolutionsinc.net",
            "auto_sync_rule": "Synced live from Storefront Public Release Banner signups (`Release Alert Signup`)",
            "status": "ACTIVE",
            "members": [
                {
                    "email": "pierre@cleardatasolutionsinc.net",
                    "full_name": "Pierre Godard",
                    "company": "Clear Data Solutions Inc.",
                    "role": "Platform Admin",
                    "response_status": "SUBSCRIBED",
                    "last_interaction": "Subscribed to All Platform & Data Product Releases",
                    "utm_source": "direct",
                },
            ],
        },
    ]

    for idx, dl in enumerate(dist_lists, start=1):
        upsert_iad(dl["cfg_name"], "marketing_distribution_lists", dl["name"], idx, dl)
    print(f"  [DIST LISTS] Seeded {len(dist_lists)} Campaign Response Distribution Lists in `marketing_distribution_lists`.")

    # 3. Ensure `admin_rbac_groups` include `marketing_ops` (Tab 9) and `marketing_tables` (Tab 10)
    rbac_rows = (
        dv.request("GET", "cds_iad_configs?$filter=cds_domain eq 'admin_rbac_groups'&$select=cds_iad_configid,cds_name,cds_payload_json", prefer_representation=False)
        .json()
        .get("value", [])
    )
    for r in rbac_rows:
        try:
            payload = json.loads(r.get("cds_payload_json") or "{}")
            tabs = payload.get("studio_tabs")
            if isinstance(tabs, list) and "marketing" in tabs:
                changed = False
                for extra_tab in ("marketing_ops", "marketing_tables"):
                    if extra_tab not in tabs:
                        tabs.append(extra_tab)
                        changed = True
                if changed:
                    dv.request(
                        "PATCH",
                        f"cds_iad_configs({r['cds_iad_configid']})",
                        json_body={"cds_payload_json": json.dumps(payload)},
                        prefer_representation=False,
                    )
                    print(f"  [RBAC] Updated `{r['cds_name']}` with Tabs 9 & 10 (`marketing_ops`, `marketing_tables`).")
        except Exception:
            pass

    print("=== Seeding Complete! ===")


if __name__ == "__main__":
    main()
