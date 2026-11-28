import csv
import io
import json
from typing import Any, Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from app.iad_engine import get_iad_singleton, load_iad_domain
from app.services.dataverse import DataverseService

router = APIRouter(prefix="/v1/advisor", tags=["I-A-D Persona Solution Advisor"])
dv = DataverseService()

DEFAULT_PERSONA_WEIGHTS: dict[str, dict[str, Any]] = {
    "ceo": {
        "label": "Chief Executive Officer (CEO / President)",
        "weights": {"roi_speed": 0.45, "governance_trust": 0.25, "cost_predictability": 0.15, "bi_self_service": 0.15},
        "priority_summary": "Maximizes 3-year Net ROI, 14–21 day time-to-value, and board-level risk reduction.",
    },
    "budget-director": {
        "label": "Budget Director / CFO / FP&A",
        "weights": {"roi_speed": 0.30, "governance_trust": 0.15, "cost_predictability": 0.45, "bi_self_service": 0.10},
        "priority_summary": "Prioritizes hard FinOps spend caps, predictable annual licensing, and zero surprise cloud overages.",
    },
    "procurement-officer": {
        "label": "Procurement Officer / Vendor Management",
        "weights": {"roi_speed": 0.15, "governance_trust": 0.25, "cost_predictability": 0.50, "bi_self_service": 0.10},
        "priority_summary": "Enforces SLA remedies, transparent multi-workspace licensing, and client-funded BYOC terms.",
    },
    "vp-data-architect": {
        "label": "VP Data & Analytics / Enterprise Architect",
        "weights": {"roi_speed": 0.25, "governance_trust": 0.40, "cost_predictability": 0.15, "bi_self_service": 0.20},
        "priority_summary": "Optimizes Unity Catalog lineage, open Delta Sharing, schema contracts, and multi-cloud scale.",
    },
    "infosec-compliance": {
        "label": "CISO / InfoSec & Compliance Officer",
        "weights": {"roi_speed": 0.10, "governance_trust": 0.65, "cost_predictability": 0.15, "bi_self_service": 0.10},
        "priority_summary": "Requires automated PII/PHI column masking, zero-copy isolation, and 7-year audit trails.",
    },
}

DEFAULT_SOLUTION_ARCHITECTURES: list[dict[str, Any]] = [
    {
        "slug": "databricks-dw",
        "sku": "CDS-DBX-LAKEHOUSE-V1",
        "name": "Databricks Lakehouse & Unity Catalog DW",
        "category": "Multi-Cloud Lakehouse & AI DW",
        "min_rows_threshold": 0,
        "requires_pii_guard": False,
        "base_annual_usd": 54000,
        "deployment_days": 21,
        "scores": {"roi_speed": 92, "governance_trust": 98, "cost_predictability": 88, "bi_self_service": 84},
        "highlights": [
            "Open Delta Sharing (zero-copy BYOC binding with $0 CDS compute liability)",
            "Automated Unity Catalog PII/PHI column masking & 7-year audit lineage",
            "Hard DBU & query-quota FinOps caps preventing storm/batch spend spikes",
        ],
        "fit_condition": "Best for multi-cloud analytics, large datasets, PII/regulated governance & AI readiness.",
    },
    {
        "slug": "azure-fabric-synapse",
        "sku": "CDS-AZ-FABRIC-DW-V1",
        "name": "Azure Enterprise DW (Microsoft Fabric / Synapse / SQL Server)",
        "category": "Microsoft Data Estate & Modernization",
        "min_rows_threshold": 0,
        "requires_pii_guard": False,
        "base_annual_usd": 48000,
        "deployment_days": 18,
        "scores": {"roi_speed": 90, "governance_trust": 91, "cost_predictability": 94, "bi_self_service": 90},
        "highlights": [
            "Native Entra ID, Microsoft Purview lineage & Dynamics 365 / Office 365 sync",
            "Predictable capacity reservation with automated pause/scale spend guardrails",
            "Turnkey SQL Server / Oracle migration into governed OneLake / Synapse",
        ],
        "fit_condition": "Best for Microsoft-centric enterprises prioritizing predictable capacity pricing & SQL/ERP unification.",
    },
    {
        "slug": "powerbi-governed-etl",
        "sku": "CDS-PBI-ETL-PACK-V1",
        "name": "Power BI + Governed Semantic ETL Accelerator",
        "category": "Executive BI & Rapid Self-Service Reporting",
        "min_rows_threshold": 0,
        "max_rows_threshold": 2500000,
        "requires_pii_guard": False,
        "base_annual_usd": 36000,
        "deployment_days": 14,
        "scores": {"roi_speed": 96, "governance_trust": 84, "cost_predictability": 96, "bi_self_service": 98},
        "highlights": [
            "14-day rapid deployment with CFO-ready executive scorecards & row-level security",
            "Lowest entry subscription tier ($3,000/mo) with flat-rate refresh guardrails",
            "Eliminates brittle spreadsheet extracts via certified semantic data contracts",
        ],
        "fit_condition": "Best for rapid executive visibility, financial/procurement scorecards & datasets under 2.5M rows.",
    },
]


def load_persona_weights() -> dict[str, dict[str, Any]]:
    """Load persona scoring weights dynamically from Dataverse cds_iad_configs (domain='advisor_personas')."""
    rows = load_iad_domain("advisor_personas")
    if not rows:
        return DEFAULT_PERSONA_WEIGHTS
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        slug = r.get("slug") or r.get("key")
        if slug and isinstance(r.get("weights"), dict):
            out[slug] = {
                "label": r.get("label") or slug,
                "weights": r["weights"],
                "priority_summary": r.get("priority_summary") or "",
            }
    return out or DEFAULT_PERSONA_WEIGHTS


def load_solution_architectures() -> list[dict[str, Any]]:
    """Load candidate DW/BI architectures from Dataverse cds_iad_configs (domain='advisor_solutions')."""
    rows = load_iad_domain("advisor_solutions")
    if not rows:
        return DEFAULT_SOLUTION_ARCHITECTURES
    out: list[dict[str, Any]] = []
    for r in rows:
        if isinstance(r.get("scores"), dict):
            out.append(
                {
                    "slug": r.get("slug") or r.get("key"),
                    "sku": r.get("sku") or "CDS-SOL-V1",
                    "name": r.get("label") or r.get("name"),
                    "category": r.get("category") or "Governed Data Solution",
                    "min_rows_threshold": int(r.get("min_rows_threshold", 0)),
                    "max_rows_threshold": r.get("max_rows_threshold"),
                    "requires_pii_guard": bool(r.get("requires_pii_guard", False)),
                    "base_annual_usd": int(r.get("base_annual_usd", 48000)),
                    "deployment_days": int(r.get("deployment_days", 21)),
                    "scores": r["scores"],
                    "highlights": r.get("highlights") or [],
                    "fit_condition": r.get("fit_condition") or "",
                }
            )
    return out or DEFAULT_SOLUTION_ARCHITECTURES


def analyze_uploaded_file(filename: str, raw_bytes: bytes) -> dict[str, Any]:
    """
    Lightweight V1 file profiler (CSV & JSON) — extracts schema, row count, PII column
    indicators, and any spend/volume hints in memory without persisting raw sensitive data.
    """
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    columns: list[str] = []
    sample_rows: list[dict[str, Any]] = []
    total_rows = 0

    text = raw_bytes.decode("utf-8-sig", errors="replace")

    if ext == "json":
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            for k, v in parsed.items():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    sample_rows = v
                    break
            if not sample_rows:
                sample_rows = [parsed]
        elif isinstance(parsed, list):
            sample_rows = [x for x in parsed if isinstance(x, dict)]
        total_rows = len(sample_rows)
        if sample_rows:
            columns = list(sample_rows[0].keys())
    else:
        # Default CSV / TSV parser
        sample_chunk = text[:4096]
        delimiter = "	" if sample_chunk.count("	") > sample_chunk.count(",") else ","
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        columns = list(reader.fieldnames or [])
        for row in reader:
            total_rows += 1
            if len(sample_rows) < 25:
                sample_rows.append(row)

    if not columns:
        raise HTTPException(
            status_code=400,
            detail="Could not detect columns in uploaded file. Please upload a valid CSV or JSON file with headers.",
        )

    pii_keywords = ("ssn", "email", "phone", "address", "dob", "birth", "patient", "meter", "account", "salary", "tax", "name")
    pii_columns = [c for c in columns if any(k in c.lower() for k in pii_keywords)]

    # Detect if file contains explicit row_volume or current_spend_usd hints
    estimated_rows = total_rows
    detected_monthly_spend = 0.0
    for r in sample_rows:
        for k, v in r.items():
            kl = k.lower()
            try:
                num = float(str(v).replace("$", "").replace(",", "").strip())
            except Exception:
                continue
            if any(x in kl for x in ("row_count", "rows", "records", "volume")):
                estimated_rows = max(estimated_rows, int(num))
            if any(x in kl for x in ("spend", "cost", "budget", "fee")):
                detected_monthly_spend += num

    return {
        "filename": filename,
        "file_type": ext.upper() or "CSV",
        "column_count": len(columns),
        "columns": columns[:20],
        "sampled_row_count": total_rows,
        "effective_workload_rows": estimated_rows,
        "pii_columns_detected": pii_columns,
        "has_pii_risk": len(pii_columns) > 0,
        "detected_spend_signal_usd": round(detected_monthly_spend, 2),
    }


@router.get("/config")
def get_advisor_config() -> dict[str, Any]:
    """Return Dataverse I-A-D configured personas and candidate DW/BI architectures."""
    personas = load_persona_weights()
    return {
        "personas": [
            {"slug": k, "label": v["label"], "priority_summary": v["priority_summary"], "weights": v["weights"]}
            for k, v in personas.items()
        ],
        "supported_formats": ["CSV (.csv)", "JSON (.json)"],
    }


DEFAULT_CDS_BENCHMARK_CSV = (
    "substation_id,customer_email,account_number,load_kw,outage_minutes,current_dw_monthly_spend_usd,row_count_estimate\n"
    "SUB-101,ops1@enterprise.com,ACCT-88412,4820.5,12,6200,3200000\n"
    "SUB-102,ops2@enterprise.com,ACCT-88419,5190.2,0,6200,3200000\n"
    "SUB-103,ops3@enterprise.com,ACCT-88425,3910.8,4,6200,3200000\n"
)


@router.post("/evaluate")
async def evaluate_persona_and_data_file(
    persona_slug: str = Form(...),
    data_source_mode: str = Form(default="default_file"),  # "default_file" | "custom_upload"
    target_cloud: str = Form(default="Multi-Cloud"),
    visitor_email: Optional[str] = Form(default=None),
    visitor_company: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
) -> dict[str, Any]:
    """
    Analyze uploaded data file + selected executive persona using Dataverse I-A-D scoring weights.
    Returns ONLY architectures that satisfy the selection criteria, highlights the #1 Best Solution,
    explains how the score was produced, and provides a side-by-side comparison matrix.
    """
    if data_source_mode == "custom_upload":
        if file is None or not (file.filename or "").strip():
            raise HTTPException(status_code=400, detail="Please select a CSV or JSON file to upload, or choose 'Process with CDS Default File'.")
        raw = await file.read()
        if not raw:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        if len(raw) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="V1 file limit is 5 MB. Upload a representative sample or schema extract.")
        profile = analyze_uploaded_file(file.filename or "upload.csv", raw)
    else:
        profile = analyze_uploaded_file("CDS_Enterprise_Benchmark_Workload.csv", DEFAULT_CDS_BENCHMARK_CSV.encode("utf-8"))
    personas = load_persona_weights()
    persona = personas.get(persona_slug) or next(iter(personas.values()))
    weights: dict[str, float] = persona["weights"]

    architectures = load_solution_architectures()
    rows_vol = profile["effective_workload_rows"]
    has_pii = profile["has_pii_risk"]

    qualifying: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    for arch in architectures:
        max_r = arch.get("max_rows_threshold")
        min_r = arch.get("min_rows_threshold", 0)
        if rows_vol < min_r:
            excluded.append({"name": arch["name"], "reason": f"Requires >= {min_r:,} rows (file has {rows_vol:,})."})
            continue
        if max_r is not None and rows_vol > int(max_r):
            excluded.append({
                "name": arch["name"],
                "reason": f"Optimized for <= {int(max_r):,} rows; uploaded workload ({rows_vol:,} rows) requires a full Warehouse/Lakehouse engine.",
            })
            continue

        sc = arch["scores"]
        # Dynamic adjustments driven by uploaded file telemetry
        gov_score = min(100, sc["governance_trust"] + (4 if has_pii and arch["slug"] == "databricks-dw" else 0))
        cloud_bonus = 4 if (
            ("azure" in target_cloud.lower() and arch["slug"] == "azure-fabric-synapse")
            or ("aws" in target_cloud.lower() and arch["slug"] == "databricks-dw")
            or ("gcp" in target_cloud.lower() and arch["slug"] == "databricks-dw")
        ) else 0

        weighted_total = round(
            sc["roi_speed"] * weights.get("roi_speed", 0.25)
            + gov_score * weights.get("governance_trust", 0.25)
            + sc["cost_predictability"] * weights.get("cost_predictability", 0.25)
            + sc["bi_self_service"] * weights.get("bi_self_service", 0.25)
            + cloud_bonus,
            1,
        )

        avoided_cost = max(260000, arch["base_annual_usd"] * 4)
        net_roi_multiple = round(avoided_cost / arch["base_annual_usd"], 1)
        payback_months = round((arch["base_annual_usd"] / (avoided_cost / 12)), 1)

        qualifying.append({
            **arch,
            "match_score": weighted_total,
            "net_roi_multiple": f"{net_roi_multiple}x",
            "payback_months": payback_months,
            "score_breakdown": {
                "roi_speed_weighted": round(sc["roi_speed"] * weights.get("roi_speed", 0.25), 1),
                "governance_weighted": round(gov_score * weights.get("governance_trust", 0.25), 1),
                "cost_predictability_weighted": round(sc["cost_predictability"] * weights.get("cost_predictability", 0.25), 1),
                "bi_self_service_weighted": round(sc["bi_self_service"] * weights.get("bi_self_service", 0.25), 1),
                "cloud_alignment_bonus": cloud_bonus,
            },
        })

    qualifying.sort(key=lambda x: x["match_score"], reverse=True)
    best = qualifying[0] if qualifying else None

    # Persist evaluation telemetry in Dataverse cds_intent_signals
    try:
        dv.request(
            "POST",
            "cds_intent_signals",
            json_body={
                "cds_name": f"adv-{persona_slug[:14]}",
                "cds_signal_type": 715000001,
                "cds_cta_source": f"Advisor Upload: {profile['filename']}",
                "cds_visitor_email": (visitor_email or "")[:200],
                "cds_visitor_company": (visitor_company or "")[:200],
                "cds_referral_detail": (
                    f"Persona: {persona['label']} | File: {profile['filename']} ({rows_vol:,} rows, "
                    f"{len(profile['pii_columns_detected'])} PII cols) | Winner: {best['name'] if best else 'None'}"
                )[:300],
            },
            prefer_representation=False,
        )
    except Exception:
        pass

    return {
        "persona": {
            "slug": persona_slug,
            "label": persona["label"],
            "priority_summary": persona["priority_summary"],
            "weights": weights,
        },
        "file_profile": profile,
        "best_solution": best,
        "qualifying_solutions": qualifying,
        "excluded_solutions": excluded,
        "methodology_explanation": [
            f"1. Parsed '{profile['filename']}' ({profile['file_type']}): detected {profile['column_count']} columns, {rows_vol:,} workload rows, and {len(profile['pii_columns_detected'])} PII/sensitive fields ({', '.join(profile['pii_columns_detected']) or 'none'}).",
            f"2. Applied Dataverse I-A-D Persona Weights for {persona['label']}: ROI/Speed {int(weights.get('roi_speed',0)*100)}%, Cost Predictability {int(weights.get('cost_predictability',0)*100)}%, Governance/Trust {int(weights.get('governance_trust',0)*100)}%, Self-Service BI {int(weights.get('bi_self_service',0)*100)}%.",
            f"3. Filtered candidate DW/BI architectures strictly to those satisfying your data scale & governance rules, selecting '{best['name'] if best else 'N/A'}' ({best['match_score'] if best else 0}/100) as the optimal fit.",
        ],
    }
