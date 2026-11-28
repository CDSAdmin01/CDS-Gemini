import json
from typing import Any
from urllib.parse import quote
from app.services.dataverse import DataverseService

dv = DataverseService()


def ensure_product_dev_hours_column() -> bool:
    """Ensure `cds_development_hours` (Integer) exists on Dynamics 365 `product` entity and publish it."""
    try:
        chk = dv.request(
            "GET",
            "EntityDefinitions(LogicalName='product')/Attributes(LogicalName='cds_development_hours')?$select=LogicalName",
            prefer_representation=False,
        )
        if chk.ok:
            print("  [SCHEMA] Column `product.cds_development_hours` already exists in Dataverse.")
            return True
    except Exception:
        pass

    attr_payload = {
        "@odata.type": "Microsoft.Dynamics.CRM.IntegerAttributeMetadata",
        "AttributeType": "Integer",
        "AttributeTypeName": {"Value": "IntegerType"},
        "SchemaName": "cds_development_hours",
        "Format": "None",
        "MinValue": 0,
        "MaxValue": 1000000,
        "DisplayName": {
            "@odata.type": "Microsoft.Dynamics.CRM.Label",
            "LocalizedLabels": [
                {"@odata.type": "Microsoft.Dynamics.CRM.LocalizedLabel", "Label": "Development Hours", "LanguageCode": 1033}
            ],
        },
        "Description": {
            "@odata.type": "Microsoft.Dynamics.CRM.Label",
            "LocalizedLabels": [
                {
                    "@odata.type": "Microsoft.Dynamics.CRM.LocalizedLabel",
                    "Label": "Total engineering hours invested to develop the product (used for HRS x Labor Cost asset valuation).",
                    "LanguageCode": 1033,
                }
            ],
        },
    }
    try:
        create_resp = dv.request(
            "POST",
            "EntityDefinitions(LogicalName='product')/Attributes",
            json_body=attr_payload,
        )
        if create_resp.ok:
            print("  [SCHEMA] Created custom column `product.cds_development_hours` in Dataverse.")
            pub_xml = (
                "<importexportxml><entities><entity>product</entity></entities></importexportxml>"
            )
            dv.request("POST", "PublishXml", json_body={"ParameterXml": pub_xml}, prefer_representation=False)
            print("  [SCHEMA] Published `product` entity customizations.")
            return True
        else:
            print(f"  [WARN] Could not create `product.cds_development_hours` via Metadata API: {create_resp.status_code} {create_resp.text[:250]}")
    except Exception as exc:
        print(f"  [WARN] Schema provisioning skipped ({exc}); using I-A-D valuation registry fallback.")
    return False


def upsert_iad(cfg_name: str, domain: str, label: str, order: int, payload: dict[str, Any]) -> None:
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
        dv.request("PATCH", f"cds_iad_configs({found[0]['cds_iad_configid']})", json_body=body, prefer_representation=False)
    else:
        dv.request("POST", "cds_iad_configs", json_body=body, prefer_representation=False)


def main() -> None:
    print("=== Seeding Product Development Hours & Asset Future Valuation (`HRS * Labor Cost`) ===")
    has_col = ensure_product_dev_hours_column()

    default_rate = 165.0
    arr_horizon_years = 3.0
    upsert_iad(
        "asset_valuation_policy",
        "policies",
        "Asset Valuation & Capitalized Engineering Hours Policy (HRS x Labor Cost)",
        10,
        {
            "default_hourly_labor_rate_usd": default_rate,
            "future_value_arr_horizon_years": arr_horizon_years,
            "formula_summary": "Capitalized Dev Value = Development Hours x Hourly Labor Rate; True Future Asset Value = Capitalized Dev Value + (3-Yr Recurring Net Contribution)",
            "gl_capitalization_account": "CAP-1650-INTANGIBLE-SOFTWARE-ASSETS",
        },
    )

    seeded_hours = {
        "CDS-GRID-TELEMETRY-V1": {"hours": 320, "rate": 165.0},
        "CDS-AI-GATEWAY-PACK-V1": {"hours": 410, "rate": 175.0},
        "CDS-NERC-AUDIT-VAULT-V1": {"hours": 240, "rate": 160.0},
    }

    prods = dv.request("GET", "products?$select=productid,productnumber,name,price,standardcost", prefer_representation=False).json().get("value", [])
    for p in prods:
        sku = p.get("productnumber") or ""
        pid = p.get("productid")
        spec = seeded_hours.get(sku, {"hours": 180, "rate": default_rate})
        hrs = int(spec["hours"])
        rate = float(spec["rate"])
        cap_dev_cost = round(hrs * rate, 2)
        annual_price = float(p.get("price") or 48000.0)
        annual_ops_cost = float(p.get("standardcost") or 9000.0)
        three_yr_net_contribution = max(0.0, (annual_price - annual_ops_cost) * arr_horizon_years)
        true_future_value = round(cap_dev_cost + three_yr_net_contribution, 2)

        if has_col and pid:
            try:
                dv.request(
                    "PATCH",
                    f"products({pid})",
                    json_body={"cds_development_hours": hrs},
                    prefer_representation=False,
                )
            except Exception as e:
                print(f"  [WARN] Could not patch `cds_development_hours` on {sku}: {e}")

        val_slug = sku.lower().replace("-", "_")[:70]
        upsert_iad(
            f"prod_val_{val_slug}",
            "product_valuations",
            f"{p.get('name', sku)} ({sku}) — {hrs} hrs @ ${rate:.0f}/hr",
            1,
            {
                "sku": sku,
                "product_id": pid,
                "development_hours": hrs,
                "hourly_labor_rate_usd": rate,
                "capitalized_dev_cost_usd": cap_dev_cost,
                "true_future_asset_value_usd": true_future_value,
            },
        )
        print(
            f"  [VALUATION] {sku}: {hrs} hrs x ${rate:.0f}/hr = ${cap_dev_cost:,.0f} CapDev | "
            f"True Future Asset Value = ${true_future_value:,.0f}"
        )

    print("=== Product Development Hours & Asset Future Valuation Complete! ===")


if __name__ == "__main__":
    main()
