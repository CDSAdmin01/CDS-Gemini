import json
import os
import socket
import subprocess
import sys
import time
import requests
from app.services.dataverse import DataverseService

dv = DataverseService()
API = "http://127.0.0.1:8000"


def ensure_api_running() -> subprocess.Popen | None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", 8000)) == 0:
            print("[INFO] FastAPI server already listening on http://127.0.0.1:8000")
            return None

    print("[INFO] Starting FastAPI server temporarily for seeding...")
    repo_root = os.path.dirname(os.path.abspath(__file__))
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=repo_root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(30):
        try:
            r = requests.get(f"{API}/health", timeout=2)
            if r.ok:
                print("[INFO] FastAPI server ready.")
                return proc
        except Exception:
            time.sleep(0.5)
    proc.terminate()
    raise RuntimeError("Timed out waiting for FastAPI server to start on port 8000.")


def upsert(entity_set: str, filter_expr: str, id_field: str, payload: dict) -> str:
    found = (
        dv.request("GET", f"{entity_set}?$filter={filter_expr}&$select={id_field}", prefer_representation=False)
        .json()
        .get("value", [])
    )
    if found:
        rec_id = found[0][id_field]
        dv.request("PATCH", f"{entity_set}({rec_id})", json_body=payload, prefer_representation=False)
        return rec_id
    try:
        resp = dv.request("POST", entity_set, json_body=payload)
    except Exception as exc:
        resp_obj = getattr(exc, "response", None)
        err_body = resp_obj.text if resp_obj is not None else str(exc)
        raise RuntimeError(f"Failed creating in {entity_set} ({payload.get('cds_name', '')}): {err_body}") from exc
    if not resp.ok:
        raise RuntimeError(f"Failed creating in {entity_set}: {resp.status_code} {resp.text}")
    return resp.json()[id_field]


def main() -> None:
    server_proc = ensure_api_running()
    try:
        # 1. Seed Storefront CMS Brand Tokens, Hero & Section Header
        cms_records = [
            {
                "cds_name": "brand_methodology_name",
                "cds_section_type": 715000000,
                "cds_header": "GovernanceFirst",
                "cds_body_html": "",
                "cds_icon_slug": "brand",
                "cds_display_order": 0,
                "cds_is_active": True,
            },
            {
                "cds_name": "paradigm_section_header",
                "cds_section_type": 715000002,
                "cds_header": "Why Enterprises Are Standardizing on Clear Data Solutions' {{brand_methodology_name}}™ Paradigm",
                "cds_body_html": "",
                "cds_icon_slug": "compass",
                "cds_display_order": 5,
                "cds_is_active": True,
            },
            {
                "cds_name": "hero_intro",
                "cds_section_type": 715000001,
                "cds_header": "Enterprise Data Products Built on {{brand_methodology_name}}™",
                "cds_body_html": (
                    "<p>Stop stitching together brittle pipelines, runaway cloud bills, and unverified feeds. "
                    "Every dataset, connector, and AI-ready stream in the Clear Data Solutions Marketplace is "
                    "certified under <strong>{{brand_methodology_name}}™</strong>—unifying data governance, "
                    "defensible ROI, predictable licensing, and turnkey project execution in one control plane.</p>"
                ),
                "cds_icon_slug": "sparkles",
                "cds_display_order": 1,
                "cds_is_active": True,
            },
            {
                "cds_name": "cba_precision_disclaimer",
                "cds_section_type": 715000003,
                "cds_header": "Benchmark Mode vs. Environment-Calibrated Precision",
                "cds_body_html": (
                    "<p><strong>Standard Market Benchmarks:</strong> Initial CBA &amp; ROI projections above are "
                    "calculated from verified industry peer medians and {{brand_methodology_name}}™ reference architectures.<br/>"
                    "<strong>Want Precision Numbers for Your Board / CFO?</strong> Request a <em>Least-Privilege Metadata "
                    "Calibration</em>. Under our {{brand_methodology_name}}™ responsibility pledge, CDS inspects only "
                    "Unity Catalog / system-table schema &amp; volume telemetry via a time-bound, read-only service principal—"
                    "<strong>zero raw customer data or PII ever leaves your perimeter</strong>.</p>"
                ),
                "cds_icon_slug": "shield-check",
                "cds_display_order": 95,
                "cds_is_active": True,
            },
            {
                "cds_name": "services_section_header",
                "cds_section_type": 715000002,
                "cds_header": "Multi-Cloud Consulting, Modernization, Networking & Technical Support",
                "cds_body_html": "Vendor-agnostic engineering across Microsoft, AWS, Google Cloud, Oracle, and IBM—covering enterprise data warehousing, zero-trust networking, legacy modernization, on-premises infrastructure, and 24/7 technical support.",
                "cds_icon_slug": "layers",
                "cds_display_order": 50,
                "cds_is_active": True,
            },
            {
                "cds_name": "service_enterprise_ai_governance",
                "cds_section_type": 715000002,
                "cds_header": "Enterprise AI, Multi-Model Routing & Agentic Governance",
                "cds_body_html": (
                    "<p>Deploy production RAG, domain copilots, and autonomous agents under <strong>{{brand_methodology_name}}™</strong>—"
                    "securing model endpoints, preventing PII prompt leakage, and enforcing token FinOps budgets to cut delivery time by 65%.</p>"
                    "<div class='mt-2 flex flex-wrap gap-1.5'>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-purple-300'>OpenAI / Azure Foundry</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-purple-300'>Anthropic Claude / AWS Bedrock</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-purple-300'>Google Gemini / Vertex AI</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-purple-300'>Open-Weight (Llama / Mistral)</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-emerald-300'>Unity AI Gateway &amp; MCP</span>"
                    "</div>"
                ),
                "cds_icon_slug": "brain",
                "cds_display_order": 50,
                "cds_is_active": True,
            },
            {
                "cds_name": "service_modernization",
                "cds_section_type": 715000002,
                "cds_header": "Application & Legacy Modernization",
                "cds_body_html": (
                    "<p>Transform legacy portals, mainframes, monolithic apps, and brittle spreadsheets into "
                    "modern, governed control planes (like this storefront experience) across AWS, Azure, GCP, Oracle, and IBM.</p>"
                    "<div class='mt-2 flex flex-wrap gap-1.5'>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-emerald-300'>UI / UX Control Planes</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-emerald-300'>Cloud-Native APIs &amp; Containers</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-emerald-300'>Oracle / IBM Re-Platforming</span>"
                    "</div>"
                ),
                "cds_icon_slug": "sparkles",
                "cds_display_order": 51,
                "cds_is_active": True,
            },
            {
                "cds_name": "service_data_warehouse",
                "cds_section_type": 715000002,
                "cds_header": "Multi-Cloud Data Warehousing & Lakehouse",
                "cds_body_html": (
                    "<p>Architecture, performance tuning, FinOps cost control, and unified catalog governance "
                    "across cloud and enterprise database engines.</p>"
                    "<div class='mt-2 flex flex-wrap gap-1.5'>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-amber-200'>Databricks</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-amber-200'>Snowflake</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-amber-200'>AWS Redshift / Glue</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-amber-200'>Google BigQuery</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-amber-200'>Microsoft Fabric / Synapse</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-slate-300'>Oracle Exadata / Autonomous</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-slate-300'>IBM Db2 / Netezza</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-slate-300'>SQL Server</span>"
                    "</div>"
                ),
                "cds_icon_slug": "database",
                "cds_display_order": 52,
                "cds_is_active": True,
            },
            {
                "cds_name": "service_migration_retirement",
                "cds_section_type": 715000002,
                "cds_header": "Data Migration & Compliant Data Retirement",
                "cds_body_html": (
                    "<p>Zero-loss cross-cloud &amp; on-prem migrations (Oracle/IBM/SQL Server to AWS, GCP, Azure, or Snowflake) "
                    "paired with compliant <strong>Data Retirement</strong> into immutable 7-year audit archives.</p>"
                    "<div class='mt-2 flex flex-wrap gap-1.5'>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-indigo-300'>Cross-Cloud ETL &amp; CDC</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-indigo-300'>Legacy DB Decommissioning</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-indigo-300'>7-Yr Compliance Archive</span>"
                    "</div>"
                ),
                "cds_icon_slug": "archive",
                "cds_display_order": 53,
                "cds_is_active": True,
            },
            {
                "cds_name": "service_networking_connectivity",
                "cds_section_type": 715000002,
                "cds_header": "Enterprise Networking & Multi-Cloud Connectivity",
                "cds_body_html": (
                    "<p>Zero-trust hybrid networking, private backbone interconnects, and software-defined perimeter "
                    "engineering connecting on-prem data centers with AWS, Google Cloud, Microsoft, Oracle, and IBM.</p>"
                    "<div class='mt-2 flex flex-wrap gap-1.5'>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-cyan-300'>AWS Direct Connect &amp; Transit Gateway</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-cyan-300'>Google Cloud Interconnect</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-cyan-300'>Azure ExpressRoute &amp; Private Link</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-cyan-300'>SD-WAN, BGP &amp; Zero-Trust Firewalls</span>"
                    "</div>"
                ),
                "cds_icon_slug": "network",
                "cds_display_order": 54,
                "cds_is_active": True,
            },
            {
                "cds_name": "service_infra_onprem_enterprise",
                "cds_section_type": 715000002,
                "cds_header": "Servers, On-Premises & Enterprise Platforms",
                "cds_body_html": (
                    "<p>Full-stack server and hybrid infrastructure engineering alongside enterprise productivity and "
                    "CRM/ERP integrations across IBM, Oracle, Linux/Windows, Office 365, and Dynamics 365.</p>"
                    "<div class='mt-2 flex flex-wrap gap-1.5'>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-slate-300'>Enterprise Servers &amp; Virtualization</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-slate-300'>IBM AIX / Power &amp; Linux</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-slate-300'>On-Premises Operations</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-sky-300'>Office 365 &amp; Dynamics 365</span>"
                    "</div>"
                ),
                "cds_icon_slug": "server",
                "cds_display_order": 55,
                "cds_is_active": True,
            },
            {
                "cds_name": "service_support_staffing_custom",
                "cds_section_type": 715000002,
                "cds_header": "Technical Support Services, Custom Dev & Staffing",
                "cds_body_html": (
                    "<p>SLA-backed <strong>Technical Support Services</strong> (Tier 2/3 escalation, DBA &amp; FinOps run-ops), "
                    "bespoke application engineering, strategic consulting, and vetted <strong>Professional Staffing</strong>.</p>"
                    "<div class='mt-2 flex flex-wrap gap-1.5'>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-emerald-300'>24/7 Managed Technical Support</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-emerald-300'>Custom Software &amp; Consulting</span>"
                    "<span class='px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-[11px] text-emerald-300'>Vetted Professional Staffing</span>"
                    "</div>"
                ),
                "cds_icon_slug": "headphones",
                "cds_display_order": 56,
                "cds_is_active": True,
            },
            {
                "cds_name": "cta_guided_architect",
                "cds_section_type": 715000003,
                "cds_header": "Need a tailored CBA model, compliance packet, or architecture walkthrough?",
                "cds_body_html": (
                    "<p>Select <strong>Guided Architecture Walkthrough</strong> to pair your team with a CDS "
                    "Solutions Architect for security review, TCO modeling, and sandbox setup.</p>"
                ),
                "cds_icon_slug": "compass",
                "cds_display_order": 90,
                "cds_is_active": True,
            },
        ]
        for item in cms_records:
            upsert("cds_storefront_contents", f"cds_name eq '{item['cds_name']}'", "cds_storefront_contentid", item)
        for obsolete_name in ("service_infra_onprem", "service_custom_staffing"):
            found_obs = dv.request(
                "GET",
                f"cds_storefront_contents?$filter=cds_name eq '{obsolete_name}'&$select=cds_storefront_contentid",
                prefer_representation=False,
            )
            if found_obs.ok and found_obs.json().get("value"):
                obs_id = found_obs.json()["value"][0]["cds_storefront_contentid"]
                dv.request(
                    "PATCH",
                    f"cds_storefront_contents({obs_id})",
                    json_body={"cds_is_active": False},
                    prefer_representation=False,
                )
        print(f"[SEEDED] {len(cms_records)} CMS tokens & headers.")

        # 2. Seed Governance-First Dimensions Repository (Header Table: 9 Dimensions across 4 Categories)
        dimension_headers = [
            {
                "cds_name": "Zero-Trust Data Governance & PII Masking",
                "cds_slug": "data-governance",
                "cds_category": 715000000,
                "cds_icon_slug": "shield",
                "cds_summary_html": (
                    "<p>Market-aligned policy enforcement at the Unity Catalog layer—masking PII/PHI/OT "
                    "identifiers before rows ever enter your workspace.</p>"
                ),
                "cds_default_playbook_html": (
                    "<ul><li>Automated Unity Catalog column &amp; row-level masking</li>"
                    "<li>Pre-mapped NERC-CIP, SOC2 Type II &amp; HIPAA compliance evidence</li>"
                    "<li>Zero-copy Delta Sharing without unmasked staging copies</li></ul>"
                ),
                "cds_display_order": 10,
                "cds_is_active": True,
            },
            {
                "cds_name": "Cost-Benefit Analysis (CBA) & Build-vs-Buy",
                "cds_slug": "cba-analysis",
                "cds_category": 715000001,
                "cds_icon_slug": "scale",
                "cds_summary_html": (
                    "<p>Pre-modeled build-vs.-buy economics quantifying avoided data engineering headcount, "
                    "compliance audit prep, and incident triage hours.</p>"
                ),
                "cds_default_playbook_html": (
                    "<p>Benchmarked against internal custom-pipeline build cost ($420K+ Year-1 engineering &amp; "
                    "audit overhead) vs. turnkey certified delivery.</p>"
                ),
                "cds_display_order": 20,
                "cds_is_active": True,
            },
            {
                "cds_name": "Defensible ROI & Payback Acceleration",
                "cds_slug": "roi-realization",
                "cds_category": 715000001,
                "cds_icon_slug": "trending-up",
                "cds_summary_html": (
                    "<p>Measurable payback inside 3–5 months with CFO-ready business cases tied directly to "
                    "operational KPIs and risk reduction.</p>"
                ),
                "cds_default_playbook_html": (
                    "<p>Includes interactive CFO/Sponsor ROI estimator calibrated to your workspace ingestion "
                    "volume and compliance audit cadence.</p>"
                ),
                "cds_display_order": 30,
                "cds_is_active": True,
            },
            {
                "cds_name": "Transparent Licensing Terms & Fee Predictability",
                "cds_slug": "licensing-fees",
                "cds_category": 715000002,
                "cds_icon_slug": "receipt",
                "cds_summary_html": (
                    "<p>Clear annual or monthly subscription tiers with enterprise-wide internal syndication "
                    "rights—no surprise per-seat or hidden egress fees.</p>"
                ),
                "cds_default_playbook_html": (
                    "<p>Standardized MSA addendum with 99.95% SLA service credits and clear multi-workspace "
                    "entitlement rights.</p>"
                ),
                "cds_display_order": 40,
                "cds_is_active": True,
            },
            {
                "cds_name": "Hard Spend Guardrails & Cost Control",
                "cds_slug": "cost-control",
                "cds_category": 715000002,
                "cds_icon_slug": "sliders",
                "cds_summary_html": (
                    "<p>Built-in compute and query-volume caps with automated FinOps alerts so cloud consumption "
                    "never exceeds approved budget thresholds.</p>"
                ),
                "cds_default_playbook_html": (
                    "<p>Enforces incremental micro-batch watermarks and Unity Catalog query quotas to eliminate "
                    "full-table scan spikes.</p>"
                ),
                "cds_display_order": 50,
                "cds_is_active": True,
            },
            {
                "cds_name": "Turnkey Project Planning & 30-60-90 Rollout",
                "cds_slug": "project-planning",
                "cds_category": 715000003,
                "cds_icon_slug": "calendar",
                "cds_summary_html": (
                    "<p>Pre-built implementation workplans with RACI ownership, security sign-off checklists, "
                    "and production cutover milestones.</p>"
                ),
                "cds_default_playbook_html": (
                    "<p>Week 1 InfoSec &amp; UC binding → Week 2 Sandbox Validation → Week 3–4 Production "
                    "Cutover &amp; Runbook Handover.</p>"
                ),
                "cds_display_order": 60,
                "cds_is_active": True,
            },
            {
                "cds_name": "Enforced Schema & SLA Data Contracts",
                "cds_slug": "data-contracts",
                "cds_category": 715000000,
                "cds_icon_slug": "file-check",
                "cds_summary_html": (
                    "<p>Upstream schema drift protection and automated quality assertions guarantee downstream "
                    "BI and AI pipelines never break silently.</p>"
                ),
                "cds_default_playbook_html": "<p>Versioned Delta contracts with automated dead-letter quarantine.</p>",
                "cds_display_order": 70,
                "cds_is_active": True,
            },
            {
                "cds_name": "Shared or Dedicated Tenant Isolation",
                "cds_slug": "tenant-isolation",
                "cds_category": 715000000,
                "cds_icon_slug": "layers",
                "cds_summary_html": (
                    "<p>Deploy on fast shared infrastructure or isolated AWS/Azure storage perimeters with "
                    "customer-managed encryption keys (CMEK).</p>"
                ),
                "cds_default_playbook_html": "<p>Supports seamless promotion from Shared POC to Dedicated Production.</p>",
                "cds_display_order": 80,
                "cds_is_active": True,
            },
            {
                "cds_name": "End-to-End Audit Lineage & Dataverse Sync",
                "cds_slug": "audit-lineage",
                "cds_category": 715000003,
                "cds_icon_slug": "git-branch",
                "cds_summary_html": (
                    "<p>Immutable Bronze-to-Gold lineage paired with native Dataverse &amp; Dynamics 365 "
                    "commercial entitlement tracking.</p>"
                ),
                "cds_default_playbook_html": "<p>7-year immutable audit trail exportable for regulatory examiners.</p>",
                "cds_display_order": 90,
                "cds_is_active": True,
            },
            {
                "cds_name": "AI Model Gateway, Token FinOps & Agentic Guardrails",
                "cds_slug": "ai-model-governance",
                "cds_category": 715000000,
                "cds_icon_slug": "brain",
                "cds_summary_html": (
                    "<p>Unified AI Gateway policy enforcement across frontier &amp; open-weight models—blocking PII "
                    "prompt leakage, capping token spend, and accelerating governed AI time-to-market.</p>"
                ),
                "cds_default_playbook_html": (
                    "<ul><li>Real-time PII/PHI redaction before external LLM inference</li>"
                    "<li>Multi-model routing (Frontier vs. Open-Weight) with per-agent token &amp; rate caps</li>"
                    "<li>Immutable prompt, tool-call (MCP), and RAG lineage audit logs</li></ul>"
                ),
                "cds_display_order": 15,
                "cds_is_active": True,
            },
        ]

        header_ids: dict[str, str] = {}
        for h in dimension_headers:
            header_ids[h["cds_slug"]] = upsert(
                "cds_dimension_headers", f"cds_slug eq '{h['cds_slug']}'", "cds_dimension_headerid", h
            )
        print(f"[SEEDED] {len(dimension_headers)} Governance-First Dimension Headers.")

        # 3. Seed Buying Roles & Tech Comfort Profiles
        roles = [
            {
                "cds_name": "Executive Sponsor / Economic Buyer",
                "cds_slug": "economic-buyer",
                "cds_summary_html": "<p>Prioritizes <strong>CBA, net ROI, payback period, and predictable licensing caps</strong>.</p>",
                "cds_display_order": 1,
                "cds_is_active": True,
            },
            {
                "cds_name": "Data Engineering & Platform Lead",
                "cds_slug": "technical-evaluator",
                "cds_summary_html": "<p>Inspects <strong>Delta schemas, Unity Catalog lineage, SLA contracts, and rollout milestones</strong>.</p>",
                "cds_display_order": 2,
                "cds_is_active": True,
            },
            {
                "cds_name": "InfoSec, Risk & Compliance Officer",
                "cds_slug": "security-compliance",
                "cds_summary_html": "<p>Audits <strong>PII column masking, NERC-CIP / SOC2 controls, and tenant isolation boundaries</strong>.</p>",
                "cds_display_order": 3,
                "cds_is_active": True,
            },
            {
                "cds_name": "FinOps & Procurement Lead",
                "cds_slug": "finops-procurement",
                "cds_summary_html": "<p>Reviews <strong>fee structure, spend caps, zero-egress terms, and SLA credit remedies</strong>.</p>",
                "cds_display_order": 4,
                "cds_is_active": True,
            },
        ]
        role_ids = {
            r["cds_slug"]: upsert("cds_buyer_roles", f"cds_slug eq '{r['cds_slug']}'", "cds_buyer_roleid", r)
            for r in roles
        }

        comfort_profiles = [
            {
                "cds_name": "Self-Service Explorer (Inspect ROI, Licensing & Specs directly)",
                "cds_slug": "self-service",
                "cds_guidance_html": "<p><strong>Self-Service Mode:</strong> Full CBA calculator, licensing schedule, and sandbox provisioning active.</p>",
                "cds_is_guided_mode": False,
                "cds_display_order": 1,
                "cds_is_active": True,
            },
            {
                "cds_name": "Collaborative Committee Review (Share CBA & Governance Briefs)",
                "cds_slug": "collaborative",
                "cds_guidance_html": "<p><strong>Committee Mode:</strong> Surfaces executive ROI alongside InfoSec &amp; FinOps checklists.</p>",
                "cds_is_guided_mode": False,
                "cds_display_order": 2,
                "cds_is_active": True,
            },
            {
                "cds_name": "Guided Architecture & Commercial Walkthrough",
                "cds_slug": "guided-walkthrough",
                "cds_guidance_html": "<p><strong>Guided Mode Active:</strong> Pairs you with a CDS Solutions Architect for custom TCO &amp; rollout planning.</p>",
                "cds_is_guided_mode": True,
                "cds_display_order": 3,
                "cds_is_active": True,
            },
        ]
        comfort_ids = {
            cp["cds_slug"]: upsert(
                "cds_comfort_profiles", f"cds_slug eq '{cp['cds_slug']}'", "cds_comfort_profileid", cp
            )
            for cp in comfort_profiles
        }

        # 4. Seed Published Products
        products = [
            {
                "sku": "CDS-GRID-TELEMETRY-V1",
                "name": "Grid Outage & Load Telemetry Stream",
                "version": "1.0.0",
                "logo_url": "https://api.dicebear.com/9.x/shapes/svg?seed=GridTelemetry",
                "tooltip_summary": "Sub-minute substation telemetry with automated PII masking and 99.95% SLA.",
                "tooltip_detail": "Refresh Cadence: 60-second micro-batch\nPII Protection: Meter IDs hashed via Unity Catalog column masks\nDQ Assertions: Zero-null substation ID & voltage range checks",
                "catalog_status": 715000000,
            },
            {
                "sku": "CDS-NERC-AUDIT-VAULT-V1",
                "name": "NERC-CIP & Asset Compliance Lineage Pack",
                "version": "1.2.0",
                "logo_url": "https://api.dicebear.com/9.x/shapes/svg?seed=NercVault",
                "tooltip_summary": "Automated audit trail and schema drift governance across multi-cloud OT/IT assets.",
                "tooltip_detail": "Compliance Standard: NERC-CIP-007 / SOC2 Type II\nLineage: End-to-end Bronze -> Silver -> Gold Unity Catalog audit log\nRetention: 7-year immutable Delta history",
                "catalog_status": 715000000,
            },
            {
                "sku": "CDS-AI-GATEWAY-PACK-V1",
                "name": "GovernanceFirst™ Enterprise AI & RAG Accelerator",
                "version": "1.0.0",
                "logo_url": "https://api.dicebear.com/9.x/shapes/svg?seed=AIGateway",
                "tooltip_summary": "Multi-model AI gateway (Foundry, Bedrock, Vertex, Open-Weight) with PII redaction, token caps & 14-day RAG/agent deployment.",
                "tooltip_detail": "Models: Frontier (GPT/Claude/Gemini) + Open-Weight (Llama/Mistral)\nSecurity: Zero-PII prompt redaction & Unity Catalog ACL-enforced RAG\nFinOps: Per-workspace token quotas & semantic caching (45% LLM spend reduction)",
                "catalog_status": 715000000,
            },
        ]

        prod_ids = {}
        for p in products:
            res = requests.post(f"{API}/v1/products", json=p, timeout=30)
            res.raise_for_status()
            prod_data = res.json()
            requests.post(f"{API}/v1/products/{p['sku']}/publish", timeout=30).raise_for_status()
            prod_ids[p["sku"]] = prod_data["product_id"]

        # 5. Seed Dimension Detail Records per Product (Detail Table: CBA/ROI, Licensing/Cost Control, Project Plan, Governance)
        detail_records = [
            # Grid Telemetry Product Details
            {
                "detail_key": "grid-cba-roi",
                "cds_name": "Grid Telemetry — 3-Year CBA & ROI Model",
                "header_slug": "roi-realization",
                "product_sku": "CDS-GRID-TELEMETRY-V1",
                "cds_metric_badge": "3.6x Net ROI • 3.5-Mo Payback",
                "cds_numeric_value": 360.00,
                "cds_body_html": (
                    "<p><strong>Avoided Internal Build Cost:</strong> $385,000/yr in SCADA ingestion &amp; masking engineering.<br/>"
                    "<strong>Outage Triage Savings:</strong> Cuts mean-time-to-isolate feeder faults by 70%, saving ~$240,000/yr in regulatory SLA penalties.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "annual_subscription_usd": 54000,
                    "avoided_build_annual_usd": 385000,
                    "operational_savings_annual_usd": 240000,
                    "payback_months": 3.5
                }),
                "cds_display_order": 1,
            },
            {
                "detail_key": "grid-licensing-cost",
                "cds_name": "Grid Telemetry — Licensing Terms & Hard Spend Cap",
                "header_slug": "licensing-fees",
                "product_sku": "CDS-GRID-TELEMETRY-V1",
                "cds_metric_badge": "$4,500/mo • Hard Spend Cap",
                "cds_numeric_value": 4500.00,
                "cds_body_html": (
                    "<p><strong>Subscription Tier:</strong> $4,500/mo billed annually ($54,000/yr) for up to 250 substations.<br/>"
                    "<strong>Cost Control Guardrail:</strong> Includes hard compute &amp; Delta Sharing egress cap—zero overage charges during storm surge spikes.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "monthly_fee_usd": 4500,
                    "billing_cadence": "Annual",
                    "sla_uptime": "99.95%",
                    "overage_protection": "Hard Cap Included"
                }),
                "cds_display_order": 2,
            },
            {
                "detail_key": "grid-project-plan",
                "cds_name": "Grid Telemetry — 21-Day Turnkey Rollout Plan",
                "header_slug": "project-planning",
                "product_sku": "CDS-GRID-TELEMETRY-V1",
                "cds_metric_badge": "21 Days to Production",
                "cds_numeric_value": 21.00,
                "cds_body_html": (
                    "<p><strong>Days 1–5:</strong> InfoSec review &amp; Unity Catalog recipient binding.<br/>"
                    "<strong>Days 6–14:</strong> Sandbox validation with masked meter IDs &amp; Power BI template.<br/>"
                    "<strong>Days 15–21:</strong> Production cutover, FinOps alert setup &amp; SRE handover.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "phases": [
                        {"window": "Days 1–5", "milestone": "InfoSec & Unity Catalog Recipient Binding", "owner": "CDS Architect + Client InfoSec"},
                        {"window": "Days 6–14", "milestone": "Sandbox PII Masking & Schema Validation", "owner": "Client Data Engineering"},
                        {"window": "Days 15–21", "milestone": "Production Cutover & FinOps Cap Activation", "owner": "Joint Operations"}
                    ]
                }),
                "cds_display_order": 3,
            },
            {
                "detail_key": "grid-governance",
                "cds_name": "Grid Telemetry — Market Governance & Compliance",
                "header_slug": "data-governance",
                "product_sku": "CDS-GRID-TELEMETRY-V1",
                "cds_metric_badge": "NERC-CIP • SOC2 Type II",
                "cds_numeric_value": 100.00,
                "cds_body_html": (
                    "<p><strong>PII &amp; Critical Infrastructure Control:</strong> Customer meter IDs and GPS coordinates are SHA-256 salted via Unity Catalog column masks prior to share.<br/>"
                    "<strong>Audit Readiness:</strong> Automated lineage logs satisfy NERC-CIP-007 &amp; SOC2 Type II controls.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "frameworks": ["NERC-CIP-007", "SOC2 Type II"],
                    "isolation_options": ["Shared Multi-Tenant", "Dedicated Azure/AWS Perimeter"]
                }),
                "cds_display_order": 4,
            },
            # NERC Audit Vault Product Details
            {
                "detail_key": "nerc-cba-roi",
                "cds_name": "NERC Audit Vault — Compliance CBA & ROI Model",
                "header_slug": "roi-realization",
                "product_sku": "CDS-NERC-AUDIT-VAULT-V1",
                "cds_metric_badge": "4.1x Net ROI • 2.9-Mo Payback",
                "cds_numeric_value": 410.00,
                "cds_body_html": (
                    "<p><strong>Audit Preparation Reduction:</strong> Cuts quarterly NERC-CIP &amp; SOC2 evidence gathering from 320 manual hours to 15 minutes.<br/>"
                    "<strong>Net Annual Benefit:</strong> $295,000/yr in avoided compliance consulting and audit remediation costs.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "annual_subscription_usd": 42000,
                    "avoided_build_annual_usd": 190000,
                    "operational_savings_annual_usd": 147000,
                    "payback_months": 2.9
                }),
                "cds_display_order": 1,
            },
            {
                "detail_key": "nerc-licensing-cost",
                "cds_name": "NERC Audit Vault — Licensing Terms & Cost Control",
                "header_slug": "licensing-fees",
                "product_sku": "CDS-NERC-AUDIT-VAULT-V1",
                "cds_metric_badge": "$3,500/mo • Unlimited Auditors",
                "cds_numeric_value": 3500.00,
                "cds_body_html": (
                    "<p><strong>Subscription Tier:</strong> $3,500/mo ($42,000/yr) including 7-year immutable Delta retention.<br/>"
                    "<strong>Cost Control:</strong> Unlimited read-only auditor seats and predictable flat-rate storage tier.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "monthly_fee_usd": 3500,
                    "billing_cadence": "Annual",
                    "sla_uptime": "99.99%",
                    "overage_protection": "Flat-Rate 7-Yr Retention"
                }),
                "cds_display_order": 2,
            },
            {
                "detail_key": "nerc-project-plan",
                "cds_name": "NERC Audit Vault — 14-Day Turnkey Deployment",
                "header_slug": "project-planning",
                "product_sku": "CDS-NERC-AUDIT-VAULT-V1",
                "cds_metric_badge": "14 Days to Audit-Ready",
                "cds_numeric_value": 14.00,
                "cds_body_html": (
                    "<p><strong>Days 1–4:</strong> Connect Unity Catalog system tables &amp; Dataverse audit sink.<br/>"
                    "<strong>Days 5–10:</strong> Map NERC-CIP control evidence templates.<br/>"
                    "<strong>Days 11–14:</strong> Examiner export dry-run &amp; sign-off.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "phases": [
                        {"window": "Days 1–4", "milestone": "Unity Catalog System Table & Dataverse Binding", "owner": "CDS Architect"},
                        {"window": "Days 5–10", "milestone": "NERC-CIP / SOC2 Control Mapping", "owner": "Client Compliance + CDS"},
                        {"window": "Days 11–14", "milestone": "Examiner Evidence Pack Dry-Run", "owner": "Internal Audit"}
                    ]
                }),
                "cds_display_order": 3,
            },
            {
                "detail_key": "nerc-governance",
                "cds_name": "NERC Audit Vault — Governance & Lineage Spec",
                "header_slug": "data-governance",
                "product_sku": "CDS-NERC-AUDIT-VAULT-V1",
                "cds_metric_badge": "7-Yr Immutable Ledger",
                "cds_numeric_value": 100.00,
                "cds_body_html": (
                    "<p><strong>Tamper-Evident Lineage:</strong> Captures every schema change, privilege grant, and row-level policy evaluation across Bronze, Silver, and Gold tables.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "frameworks": ["NERC-CIP-007", "SOC2 Type II", "ISO 27001"],
                    "isolation_options": ["Dedicated Storage Perimeter"]
                }),
                "cds_display_order": 4,
            },
            # Enterprise AI & RAG Accelerator Details
            {
                "detail_key": "ai-gateway-cba-roi",
                "cds_name": "Enterprise AI Accelerator — 3-Year CBA & Token ROI Model",
                "header_slug": "roi-realization",
                "product_sku": "CDS-AI-GATEWAY-PACK-V1",
                "cds_metric_badge": "4.8x Net ROI • 65% Faster Time-to-Market",
                "cds_numeric_value": 480.00,
                "cds_body_html": (
                    "<p><strong>Time-to-Market Acceleration:</strong> Cuts AI/RAG security review &amp; plumbing from 6 months to 14 days, saving $340,000/yr in platform engineering.<br/>"
                    "<strong>Token FinOps Optimization:</strong> Semantic caching &amp; intelligent frontier-to-open-weight model routing cut inference bills by 45% (~$165,000/yr).</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "annual_subscription_usd": 48000,
                    "avoided_build_annual_usd": 340000,
                    "operational_savings_annual_usd": 165000,
                    "payback_months": 2.4
                }),
                "cds_display_order": 1,
            },
            {
                "detail_key": "ai-gateway-licensing-cost",
                "cds_name": "Enterprise AI Accelerator — Licensing & Hard Token Budgets",
                "header_slug": "licensing-fees",
                "product_sku": "CDS-AI-GATEWAY-PACK-V1",
                "cds_metric_badge": "$4,000/mo • Hard Token Quota Cap",
                "cds_numeric_value": 4000.00,
                "cds_body_html": (
                    "<p><strong>Subscription Tier:</strong> $4,000/mo ($48,000/yr) covering unlimited internal business units and multi-model endpoints.<br/>"
                    "<strong>Cost Control Guardrail:</strong> Enforces per-agent token budgets, rate limits, and automated fallback to cost-efficient open-weight models so runaway agent loops never spike cloud spend.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "monthly_fee_usd": 4000,
                    "billing_cadence": "Annual",
                    "sla_uptime": "99.95%",
                    "overage_protection": "Hard Token & Rate Cap Included"
                }),
                "cds_display_order": 2,
            },
            {
                "detail_key": "ai-gateway-project-plan",
                "cds_name": "Enterprise AI Accelerator — 14-Day Governed Rollout Plan",
                "header_slug": "project-planning",
                "product_sku": "CDS-AI-GATEWAY-PACK-V1",
                "cds_metric_badge": "14 Days to Production AI",
                "cds_numeric_value": 14.00,
                "cds_body_html": (
                    "<p><strong>Days 1–3:</strong> Connect Unity AI Gateway to Azure Foundry, AWS Bedrock, or Google Vertex.<br/>"
                    "<strong>Days 4–9:</strong> Configure PII prompt redaction, ACL-filtered vector indexes &amp; token budgets.<br/>"
                    "<strong>Days 10–14:</strong> InfoSec red-team audit sign-off &amp; production copilot/agent launch.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "phases": [
                        {"window": "Days 1–3", "milestone": "AI Gateway & Multi-Model Endpoint Binding", "owner": "CDS AI Architect"},
                        {"window": "Days 4–9", "milestone": "PII Redaction, ACL Vector Index & Token Caps", "owner": "Client Data + InfoSec"},
                        {"window": "Days 10–14", "milestone": "Audit Trail Verification & Production Cutover", "owner": "Joint Operations"}
                    ]
                }),
                "cds_display_order": 3,
            },
            {
                "detail_key": "ai-gateway-governance",
                "cds_name": "Enterprise AI Accelerator — Multi-Model & Agentic Security",
                "header_slug": "data-governance",
                "product_sku": "CDS-AI-GATEWAY-PACK-V1",
                "cds_metric_badge": "Zero-PII Prompts • EU AI Act & SOC2",
                "cds_numeric_value": 100.00,
                "cds_body_html": (
                    "<p><strong>Data &amp; Prompt Protection:</strong> Strips PII/PHI/secrets before inference and enforces row/column ACLs on RAG retrieval so users only query data they are authorized to see.<br/>"
                    "<strong>Full Observability:</strong> Logs every prompt, model version, MCP tool invocation, and citation in Dataverse &amp; Unity Catalog.</p>"
                ),
                "cds_metadata_json": json.dumps({
                    "frameworks": ["SOC2 Type II", "ISO 42001 (AI Management)", "HIPAA / NERC-CIP"],
                    "supported_models": ["Azure OpenAI / Foundry", "AWS Bedrock (Claude/Titan)", "Google Vertex (Gemini)", "Llama / Mistral Open-Weight"]
                }),
                "cds_display_order": 4,
            },
        ]

        for d in detail_records:
            payload = {
                "cds_name": d["cds_name"],
                "cds_detail_key": d["detail_key"],
                "cds_metric_badge": d["cds_metric_badge"],
                "cds_numeric_value": d["cds_numeric_value"],
                "cds_body_html": d["cds_body_html"],
                "cds_metadata_json": d["cds_metadata_json"],
                "cds_display_order": d["cds_display_order"],
                "cds_is_active": True,
                "cds_dimension_header_id@odata.bind": f"/cds_dimension_headers({header_ids[d['header_slug']]})",
                "cds_product_id@odata.bind": f"/products({prod_ids[d['product_sku']]})",
            }
            upsert("cds_dimension_details", f"cds_detail_key eq '{d['detail_key']}'", "cds_dimension_detailid", payload)
        print(f"[SEEDED] {len(detail_records)} Product Dimension Detail records.")

        # 6. Seed Industry, Persona, Problem, Intent Map, Affinity & Verified Review
        ind_id = upsert("cds_industries", "cds_slug eq 'energy-utilities'", "cds_industryid", {
            "cds_name": "Energy & Utilities", "cds_slug": "energy-utilities", "cds_display_order": 1
        })
        persona_id = upsert("cds_buyer_personas", "cds_slug eq 'vp-grid-operations'", "cds_buyer_personaid", {
            "cds_name": "VP of Grid Operations", "cds_slug": "vp-grid-operations", "cds_seniority_tier": 715000000
        })
        prob_id = upsert("cds_business_problems", "cds_slug eq 'reduce-unplanned-outages'", "cds_business_problemid", {
            "cds_name": "Reduce Unplanned Substation Outages & Audit Risk",
            "cds_slug": "reduce-unplanned-outages",
            "cds_problem_summary": "Detect feeder anomalies in real time while maintaining NERC-CIP PII governance.",
        })

        upsert("cds_product_intent_maps", "cds_name eq 'Energy-VPGrid-GridTelemetry'", "cds_product_intent_mapid", {
            "cds_name": "Energy-VPGrid-GridTelemetry",
            "cds_tailored_value_prop": "Cuts outage triage latency by 70% with pre-masked meter telemetry & 3.6x verified ROI.",
            "cds_product_id@odata.bind": f"/products({prod_ids['CDS-GRID-TELEMETRY-V1']})",
            "cds_industry_id@odata.bind": f"/cds_industries({ind_id})",
            "cds_persona_id@odata.bind": f"/cds_buyer_personas({persona_id})",
            "cds_problem_id@odata.bind": f"/cds_business_problems({prob_id})",
            "cds_buyer_role_id@odata.bind": f"/cds_buyer_roles({role_ids['economic-buyer']})",
            "cds_comfort_profile_id@odata.bind": f"/cds_comfort_profiles({comfort_ids['guided-walkthrough']})",
        })

        upsert("cds_product_affinities", "cds_name eq 'GridTelemetry->NercVault'", "cds_product_affinityid", {
            "cds_name": "GridTelemetry->NercVault",
            "cds_explored_share_pct": 82,
            "cds_purchased_share_pct": 64,
            "cds_co_occurrence_rank": 1,
            "cds_industry_id@odata.bind": f"/cds_industries({ind_id})",
            "cds_persona_id@odata.bind": f"/cds_buyer_personas({persona_id})",
            "cds_anchor_product_id@odata.bind": f"/products({prod_ids['CDS-GRID-TELEMETRY-V1']})",
            "cds_recommended_product_id@odata.bind": f"/products({prod_ids['CDS-NERC-AUDIT-VAULT-V1']})",
        })

        # Dynamically resolve PrimaryNameAttribute on cds_product_review so seeding works regardless of primary column name
        rev_primary_attr = "cds_name"
        try:
            meta_resp = dv.request(
                "GET",
                "EntityDefinitions(LogicalName='cds_product_review')?$select=PrimaryNameAttribute",
                prefer_representation=False,
            )
            if meta_resp.ok:
                rev_primary_attr = meta_resp.json().get("PrimaryNameAttribute") or "cds_name"
        except Exception:
            pass

        review_headline = "Cut outage triage from 45 min to under 2"
        review_payload = {
            rev_primary_attr: review_headline,
            "cds_rating": 5,
            "cds_review_body": "Unity Catalog column masking passed our NERC-CIP audit out of the box with zero custom pipeline code.",
            "cds_reviewer_title_label": "VP of Grid Operations • Fortune 500 Utility",
            "cds_is_verified_deployment": True,
            "cds_is_featured": True,
            "cds_moderation_status": 715000001,
            "cds_product_id@odata.bind": f"/products({prod_ids['CDS-GRID-TELEMETRY-V1']})",
            "cds_industry_id@odata.bind": f"/cds_industries({ind_id})",
            "cds_persona_id@odata.bind": f"/cds_buyer_personas({persona_id})",
        }
        try:
            upsert(
                "cds_product_reviews",
                f"{rev_primary_attr} eq '{review_headline}'",
                "cds_product_reviewid",
                review_payload,
            )
            print(f"[SEEDED] Verified Product Review (primary attribute: {rev_primary_attr}).")
        except Exception as rev_exc:
            print(f"[WARN] Skipped cds_product_reviews seed ({rev_exc}); continuing to IaD & RBAC seeding...")

        # 7. Seed Infrastructure-as-Data (IaD) Runtime Configurations in Dataverse
        iad_records = [
            {
                "cds_name": "usr_pierre_cleardatasolutionsinc_net",
                "cds_domain": "admin_user_assignments",
                "cds_label": "pierre@cleardatasolutionsinc.net",
                "cds_numeric_code": 80,
                "cds_display_order": 1,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "user_id": "pierre@cleardatasolutionsinc.net",
                    "group_id": "platform_admin"
                }),
            },
            {
                "cds_name": "usr_empl_user1_cleardatasolutionsinc_net",
                "cds_domain": "admin_user_assignments",
                "cds_label": "empl_user1@cleardatasolutionsinc.net",
                "cds_numeric_code": 50,
                "cds_display_order": 2,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "user_id": "empl_user1@cleardatasolutionsinc.net",
                    "group_id": "admin_user"
                }),
            },
            {
                "cds_name": "usr_partner1_cleardatasolutionsinc_net",
                "cds_domain": "admin_user_assignments",
                "cds_label": "partner1@cleardatasolutionsinc.net",
                "cds_numeric_code": 20,
                "cds_display_order": 3,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "user_id": "partner1@cleardatasolutionsinc.net",
                    "group_id": "restricted_admin"
                }),
            },
            {
                "cds_name": "rbac_super_admin",
                "cds_domain": "admin_rbac_groups",
                "cds_label": "Super Admin (Global Admin)",
                "cds_numeric_code": 100,
                "cds_display_order": 1,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "super_admin",
                    "level": 100,
                    "members": [],
                    "permissions": ["*"],
                    "studio_tabs": ["scenarios", "catalog", "iad", "trials", "rbac"]
                }),
            },
            {
                "cds_name": "rbac_platform_admin",
                "cds_domain": "admin_rbac_groups",
                "cds_label": "Platform Admin",
                "cds_numeric_code": 80,
                "cds_display_order": 2,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "platform_admin",
                    "level": 80,
                    "members": ["pierre@cleardatasolutionsinc.net"],
                    "permissions": ["studio:*", "admin:*", "partners:*", "scenarios:*", "iad:*", "catalog:*", "trials:*"],
                    "studio_tabs": ["scenarios", "catalog", "iad", "trials", "rbac"]
                }),
            },
            {
                "cds_name": "rbac_admin_user",
                "cds_domain": "admin_rbac_groups",
                "cds_label": "Admin User (Internal Operator)",
                "cds_numeric_code": 50,
                "cds_display_order": 3,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "admin_user",
                    "level": 50,
                    "members": ["empl_user1@cleardatasolutionsinc.net"],
                    "permissions": ["studio:read", "catalog:write", "trials:write", "scenarios:seed"],
                    "studio_tabs": ["scenarios", "catalog", "trials"]
                }),
            },
            {
                "cds_name": "rbac_restricted_admin",
                "cds_domain": "admin_rbac_groups",
                "cds_label": "Restricted Admin (Partner / Scoped)",
                "cds_numeric_code": 20,
                "cds_display_order": 4,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "restricted_admin",
                    "level": 20,
                    "members": ["partner1@cleardatasolutionsinc.net"],
                    "permissions": ["studio:read_scoped", "trials:read_scoped", "partners:read"],
                    "studio_tabs": ["trials"]
                }),
            },
            {
                "cds_name": "gate_roles_ceo",
                "cds_domain": "gate_roles",
                "cds_label": "CEO / President",
                "cds_numeric_code": 1,
                "cds_display_order": 1,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "ceo-president"}),
            },
            {
                "cds_name": "gate_roles_cfo",
                "cds_domain": "gate_roles",
                "cds_label": "CFO / Budget Director",
                "cds_numeric_code": 2,
                "cds_display_order": 2,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "cfo-budget-director"}),
            },
            {
                "cds_name": "gate_roles_procurement",
                "cds_domain": "gate_roles",
                "cds_label": "Procurement Officer / Vendor Management",
                "cds_numeric_code": 3,
                "cds_display_order": 3,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "procurement-officer"}),
            },
            {
                "cds_name": "gate_roles_vp_data",
                "cds_domain": "gate_roles",
                "cds_label": "VP Data & Analytics / Architect",
                "cds_numeric_code": 4,
                "cds_display_order": 4,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "vp-data-architect"}),
            },
            {
                "cds_name": "gate_roles_ciso",
                "cds_domain": "gate_roles",
                "cds_label": "CISO / InfoSec & Compliance Officer",
                "cds_numeric_code": 5,
                "cds_display_order": 5,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "ciso-compliance"}),
            },
            {
                "cds_name": "gate_roles_cio",
                "cds_domain": "gate_roles",
                "cds_label": "CIO / Chief Technology Officer",
                "cds_numeric_code": 6,
                "cds_display_order": 6,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "cio-cto"}),
            },
            {
                "cds_name": "gate_goals_cba",
                "cds_domain": "gate_goals",
                "cds_label": "Cost-Benefit Analysis (CBA) & Build-vs-Buy",
                "cds_numeric_code": 1,
                "cds_display_order": 1,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "cba"}),
            },
            {
                "cds_name": "gate_goals_roi",
                "cds_domain": "gate_goals",
                "cds_label": "Defensible ROI & Payback Modeling",
                "cds_numeric_code": 2,
                "cds_display_order": 2,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "roi-payback"}),
            },
            {
                "cds_name": "gate_goals_databricks",
                "cds_domain": "gate_goals",
                "cds_label": "Databricks Lakehouse & Unity Catalog DW",
                "cds_numeric_code": 3,
                "cds_display_order": 3,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "databricks-lakehouse"}),
            },
            {
                "cds_name": "gate_goals_azure",
                "cds_domain": "gate_goals",
                "cds_label": "Azure Fabric / Synapse / SQL Modernization",
                "cds_numeric_code": 4,
                "cds_display_order": 4,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "azure-fabric-synapse"}),
            },
            {
                "cds_name": "gate_goals_ai",
                "cds_domain": "gate_goals",
                "cds_label": "Enterprise AI Governance & Token FinOps",
                "cds_numeric_code": 5,
                "cds_display_order": 5,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "enterprise-ai-governance"}),
            },
            {
                "cds_name": "gate_goals_pii",
                "cds_domain": "gate_goals",
                "cds_label": "Zero-PII Masking & Regulatory Compliance",
                "cds_numeric_code": 6,
                "cds_display_order": 6,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "zero-pii-compliance"}),
            },
            {
                "cds_name": "gate_goals_finops",
                "cds_domain": "gate_goals",
                "cds_label": "Hard Spend Guardrails & Cloud Cost Control",
                "cds_numeric_code": 7,
                "cds_display_order": 7,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "finops-cost-control"}),
            },
            {
                "cds_name": "adv_persona_ceo",
                "cds_domain": "advisor_personas",
                "cds_label": "Chief Executive Officer (CEO / President)",
                "cds_numeric_code": 1,
                "cds_display_order": 1,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "ceo",
                    "priority_summary": "Maximizes 3-year Net ROI, 14–21 day time-to-value, and board-level risk reduction.",
                    "weights": {"roi_speed": 0.45, "governance_trust": 0.25, "cost_predictability": 0.15, "bi_self_service": 0.15}
                }),
            },
            {
                "cds_name": "adv_persona_budget",
                "cds_domain": "advisor_personas",
                "cds_label": "Budget Director / CFO / FP&A",
                "cds_numeric_code": 2,
                "cds_display_order": 2,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "budget-director",
                    "priority_summary": "Prioritizes hard FinOps spend caps, predictable annual licensing, and zero surprise cloud overages.",
                    "weights": {"roi_speed": 0.30, "governance_trust": 0.15, "cost_predictability": 0.45, "bi_self_service": 0.10}
                }),
            },
            {
                "cds_name": "adv_persona_procurement",
                "cds_domain": "advisor_personas",
                "cds_label": "Procurement Officer / Vendor Management",
                "cds_numeric_code": 3,
                "cds_display_order": 3,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "procurement-officer",
                    "priority_summary": "Enforces SLA remedies, transparent multi-workspace licensing, and client-funded BYOC terms.",
                    "weights": {"roi_speed": 0.15, "governance_trust": 0.25, "cost_predictability": 0.50, "bi_self_service": 0.10}
                }),
            },
            {
                "cds_name": "adv_persona_architect",
                "cds_domain": "advisor_personas",
                "cds_label": "VP Data & Analytics / Enterprise Architect",
                "cds_numeric_code": 4,
                "cds_display_order": 4,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "vp-data-architect",
                    "priority_summary": "Optimizes Unity Catalog lineage, open Delta Sharing, schema contracts, and multi-cloud scale.",
                    "weights": {"roi_speed": 0.25, "governance_trust": 0.40, "cost_predictability": 0.15, "bi_self_service": 0.20}
                }),
            },
            {
                "cds_name": "adv_persona_infosec",
                "cds_domain": "advisor_personas",
                "cds_label": "CISO / InfoSec & Compliance Officer",
                "cds_numeric_code": 5,
                "cds_display_order": 5,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "infosec-compliance",
                    "priority_summary": "Requires automated PII/PHI column masking, zero-copy isolation, and 7-year audit trails.",
                    "weights": {"roi_speed": 0.10, "governance_trust": 0.65, "cost_predictability": 0.15, "bi_self_service": 0.10}
                }),
            },
            {
                "cds_name": "adv_sol_databricks",
                "cds_domain": "advisor_solutions",
                "cds_label": "Databricks Lakehouse & Unity Catalog DW",
                "cds_numeric_code": 1,
                "cds_display_order": 1,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "databricks-dw",
                    "sku": "CDS-DBX-LAKEHOUSE-V1",
                    "category": "Multi-Cloud Lakehouse & AI DW",
                    "min_rows_threshold": 0,
                    "base_annual_usd": 54000,
                    "deployment_days": 21,
                    "scores": {"roi_speed": 92, "governance_trust": 98, "cost_predictability": 88, "bi_self_service": 84},
                    "fit_condition": "Best for multi-cloud analytics, large datasets, PII/regulated governance & AI readiness.",
                    "highlights": [
                        "Open Delta Sharing (zero-copy BYOC binding with $0 CDS compute liability)",
                        "Automated Unity Catalog PII/PHI column masking & 7-year audit lineage",
                        "Hard DBU & query-quota FinOps caps preventing storm/batch spend spikes"
                    ]
                }),
            },
            {
                "cds_name": "adv_sol_azure_dw",
                "cds_domain": "advisor_solutions",
                "cds_label": "Azure Enterprise DW (Microsoft Fabric / Synapse / SQL Server)",
                "cds_numeric_code": 2,
                "cds_display_order": 2,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "azure-fabric-synapse",
                    "sku": "CDS-AZ-FABRIC-DW-V1",
                    "category": "Microsoft Data Estate & Modernization",
                    "min_rows_threshold": 0,
                    "base_annual_usd": 48000,
                    "deployment_days": 18,
                    "scores": {"roi_speed": 90, "governance_trust": 91, "cost_predictability": 94, "bi_self_service": 90},
                    "fit_condition": "Best for Microsoft-centric enterprises prioritizing predictable capacity pricing & SQL/ERP unification.",
                    "highlights": [
                        "Native Entra ID, Microsoft Purview lineage & Dynamics 365 / Office 365 sync",
                        "Predictable capacity reservation with automated pause/scale spend guardrails",
                        "Turnkey SQL Server / Oracle migration into governed OneLake / Synapse"
                    ]
                }),
            },
            {
                "cds_name": "adv_sol_powerbi_etl",
                "cds_domain": "advisor_solutions",
                "cds_label": "Power BI + Governed Semantic ETL Accelerator",
                "cds_numeric_code": 3,
                "cds_display_order": 3,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "powerbi-governed-etl",
                    "sku": "CDS-PBI-ETL-PACK-V1",
                    "category": "Executive BI & Rapid Self-Service Reporting",
                    "min_rows_threshold": 0,
                    "max_rows_threshold": 2500000,
                    "base_annual_usd": 36000,
                    "deployment_days": 14,
                    "scores": {"roi_speed": 96, "governance_trust": 84, "cost_predictability": 96, "bi_self_service": 98},
                    "fit_condition": "Best for rapid executive visibility, financial/procurement scorecards & datasets under 2.5M rows.",
                    "highlights": [
                        "14-day rapid deployment with CFO-ready executive scorecards & row-level security",
                        "Lowest entry subscription tier ($3,000/mo) with flat-rate refresh guardrails",
                        "Eliminates brittle spreadsheet extracts via certified semantic data contracts"
                    ]
                }),
            },
            {
                "cds_name": "provisioning_policy",
                "cds_domain": "policies",
                "cds_label": "I-A-D Client-Funded Compute & Auto-Converting Trial Policy",
                "cds_numeric_code": 1,
                "cds_display_order": 3,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "trial_duration_days": 14,
                    "auto_convert_to_paid": True,
                    "zero_cds_compute_liability": True,
                    "architectural_paradigm": "Infrastructure-as-Data (I-A-D)",
                    "policy_headline": "Client-Funded Compute Only • 14-Day Governed Trial Auto-Converts to Paid Subscription",
                    "policy_summary": "Clear Data Solutions operates a pure Infrastructure-as-Data (I-A-D) control plane—never burning CDS cloud credits on unvetted trial clusters. Provisioning requires either (A) your own BYOC workspace/metastore for zero-copy Delta Sharing, or (B) explicit written authorization to deploy inside your cloud subscription. All trials automatically convert to a paid subscription on Day 15 unless cancelled in writing prior to expiration."
                }),
            },
            {
                "cds_name": "rel_topic_all",
                "cds_domain": "release_topics",
                "cds_label": "All Releases",
                "cds_numeric_code": 1,
                "cds_display_order": 1,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "all-releases", "full_label": "All Platform & Data Product Releases"}),
            },
            {
                "cds_name": "rel_topic_newsletter",
                "cds_domain": "release_topics",
                "cds_label": "Newsletter",
                "cds_numeric_code": 2,
                "cds_display_order": 2,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "newsletter", "full_label": "Clear Data Solutions Executive Newsletter"}),
            },
            {
                "cds_name": "rel_topic_data_products",
                "cds_domain": "release_topics",
                "cds_label": "Data Products",
                "cds_numeric_code": 3,
                "cds_display_order": 3,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "data-products", "full_label": "Data Products & GovernanceFirst Packs"}),
            },
            {
                "cds_name": "rel_topic_enterprise_ai",
                "cds_domain": "release_topics",
                "cds_label": "Enterprise AI",
                "cds_numeric_code": 4,
                "cds_display_order": 4,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "enterprise-ai", "full_label": "Enterprise AI & Multi-Cloud Gateways"}),
            },
            {
                "cds_name": "rel_topic_partner_updates",
                "cds_domain": "release_topics",
                "cds_label": "Partner Updates",
                "cds_numeric_code": 5,
                "cds_display_order": 5,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "partner-updates", "full_label": "Partner Co-Sell Program Updates"}),
            },
            {
                "cds_name": "cta_gate_policy",
                "cds_domain": "policies",
                "cds_label": "Universal CTA Intent Gate Policy",
                "cds_numeric_code": 1,
                "cds_display_order": 1,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "enabled": True,
                    "require_for_continue": True,
                    "require_for_all_ctas": True,
                    "modal_eyebrow": "ClearDataSolutionsInc.net • Executive Access & Intent Verification",
                    "modal_title": "Verify Your Work Profile to Continue",
                    "modal_subtitle": "Unlock interactive CBA/ROI models, licensing caps, 30-60-90 day rollout blueprints, and sandbox specifications—persisted directly to your Dynamics 365 advisory profile."
                }),
            },
            {
                "cds_name": "public_release_banner",
                "cds_domain": "policies",
                "cds_label": "Public Release & Continuous Updates Banner",
                "cds_numeric_code": 1,
                "cds_display_order": 2,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "enabled": True,
                    "status_badge": "Public Release • Continuous Updates in Progress",
                    "headline": "Site Under Active Continuous Enhancement — Check Back Regularly for Latest Releases",
                    "message": "ClearDataSolutionsInc.net is live in public release with continuous weekly rollouts across GovernanceFirst™ data products, multi-cloud AI gateways, and sandbox automation. Prefer automatic notifications? Leave your email to receive instant release alerts."
                }),
            },
            {
                "cds_name": "cloud_target_aws",
                "cds_domain": "cloud_targets",
                "cds_label": "Amazon Web Services (AWS Databricks / Redshift / S3 / Lake Formation)",
                "cds_numeric_code": 2,
                "cds_display_order": 1,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "aws",
                    "delivery_note": "Unity Catalog cross-account Delta Sharing, AWS Direct Connect private link & AWS KMS encryption."
                , "option_code": 715000001}),
            },
            {
                "cds_name": "cloud_target_gcp",
                "cds_domain": "cloud_targets",
                "cds_label": "Google Cloud Platform (GCP Databricks / BigQuery / Cloud Interconnect)",
                "cds_numeric_code": 3,
                "cds_display_order": 2,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "gcp",
                    "delivery_note": "Unity Catalog open Delta Sharing & BigQuery Omni governed tables over dedicated Cloud Interconnect."
                , "option_code": 715000002}),
            },
            {
                "cds_name": "cloud_target_azure",
                "cds_domain": "cloud_targets",
                "cds_label": "Microsoft Azure (Databricks / Fabric / Synapse / Purview)",
                "cds_numeric_code": 1,
                "cds_display_order": 3,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "azure",
                    "delivery_note": "Zero-copy Delta Sharing over ExpressRoute / Private Link with Entra ID & Purview lineage sync."
                , "option_code": 715000000}),
            },
            {
                "cds_name": "cloud_target_snowflake",
                "cds_domain": "cloud_targets",
                "cds_label": "Snowflake Multi-Cloud (AWS / GCP / Azure)",
                "cds_numeric_code": 4,
                "cds_display_order": 4,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "snowflake",
                    "delivery_note": "Governed Iceberg / Delta Uniform share with column-level masking policies."
                , "option_code": 715000003}),
            },
            {
                "cds_name": "cloud_target_hybrid",
                "cds_domain": "cloud_targets",
                "cds_label": "Hybrid / On-Prem Federation (Oracle / IBM / Multi-Cloud Networking)",
                "cds_numeric_code": 5,
                "cds_display_order": 5,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({
                    "slug": "hybrid",
                    "delivery_note": "Zero-trust SD-WAN / BGP interconnect bridging Oracle, IBM Db2 & on-prem servers with cloud lakehouses."
                , "option_code": 715000004}),
            },
            {
                "cds_name": "ref_azure_marketplace",
                "cds_domain": "referral_sources",
                "cds_label": "Microsoft / Azure Marketplace",
                "cds_numeric_code": 1,
                "cds_display_order": 1,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "azure-marketplace", "option_code": 715000000}),
            },
            {
                "cds_name": "ref_databricks_partner",
                "cds_domain": "referral_sources",
                "cds_label": "Databricks Partner / Field Team",
                "cds_numeric_code": 2,
                "cds_display_order": 2,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "databricks-partner", "option_code": 715000001}),
            },
            {
                "cds_name": "ref_linkedin_social",
                "cds_domain": "referral_sources",
                "cds_label": "LinkedIn / Executive Social",
                "cds_numeric_code": 3,
                "cds_display_order": 3,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "linkedin-social", "option_code": 715000002}),
            },
            {
                "cds_name": "ref_conference_event",
                "cds_domain": "referral_sources",
                "cds_label": "Industry Conference / Event",
                "cds_numeric_code": 4,
                "cds_display_order": 4,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "conference-event", "option_code": 715000003}),
            },
            {
                "cds_name": "ref_peer_referral",
                "cds_domain": "referral_sources",
                "cds_label": "Peer / Colleague Referral",
                "cds_numeric_code": 5,
                "cds_display_order": 5,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "peer-referral", "option_code": 715000004}),
            },
            {
                "cds_name": "ref_organic_search",
                "cds_domain": "referral_sources",
                "cds_label": "Organic Search / Web",
                "cds_numeric_code": 6,
                "cds_display_order": 6,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "organic-search", "option_code": 715000005}),
            },
            {
                "cds_name": "ref_direct_outbound",
                "cds_domain": "referral_sources",
                "cds_label": "Direct / Outbound Outreach",
                "cds_numeric_code": 7,
                "cds_display_order": 7,
                "cds_is_active": True,
                "cds_payload_json": json.dumps({"slug": "direct-outbound", "option_code": 715000006}),
            },
        ]
        for cfg in iad_records:
            upsert("cds_iad_configs", f"cds_name eq '{cfg['cds_name']}'", "cds_iad_configid", cfg)
        print(f"[SEEDED] {len(iad_records)} Infrastructure-as-Data (IaD) runtime configurations.")

        print("\n=== v15 IaD, CRM Lead Capture & Public Release Seeding Complete! ===")
    finally:
        if server_proc is not None:
            server_proc.terminate()
            server_proc.wait(timeout=10)


if __name__ == "__main__":
    main()
