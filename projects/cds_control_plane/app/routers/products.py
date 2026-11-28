from fastapi import APIRouter, HTTPException
from app.models import CatalogStatus, ProductResponse, ProductUpsertRequest
from app.services.dataverse import DataverseService

router = APIRouter(prefix="/v1/products", tags=["Marketplace Catalog"])
dv = DataverseService()


def _format_product(record: dict) -> ProductResponse:
    status_val = record.get("cds_catalog_status")
    status_label = (
        CatalogStatus(status_val).name if status_val in CatalogStatus._value2member_map_ else "UNKNOWN"
    )
    return ProductResponse(
        product_id=record["productid"],
        sku=record["productnumber"],
        name=record["name"],
        version=record.get("cds_product_version") or "1.0.0",
        logo_url=record.get("cds_logo_url") or "",
        tooltip_summary=record.get("cds_tooltip_summary") or "",
        tooltip_detail=record.get("cds_tooltip_detail") or "",
        catalog_status=status_label,
        statecode=record.get("statecode", 0),
    )


@router.post("", response_model=ProductResponse)
def upsert_product(payload: ProductUpsertRequest) -> ProductResponse:
    existing = dv.request(
        "GET",
        f"products?$filter=productnumber eq '{payload.sku}'&$select=productid",
        prefer_representation=False,
    ).json().get("value", [])

    body: dict = {
        "name": payload.name,
        "productnumber": payload.sku,
        "description": payload.description or payload.tooltip_summary,
        "cds_product_version": payload.version,
        "cds_logo_url": str(payload.logo_url),
        "cds_tooltip_summary": payload.tooltip_summary,
        "cds_tooltip_detail": payload.tooltip_detail,
        "cds_catalog_status": int(payload.catalog_status),
        "cds_provisioning_type": int(payload.provisioning_type),
        "cds_default_isolation_tier": int(payload.default_isolation_tier),
        "cds_syndication_scope": int(payload.syndication_scope),
    }

    if payload.logo_base64:
        body["entityimage"] = payload.logo_base64

    if existing:
        product_id = existing[0]["productid"]
        resp = dv.request("PATCH", f"products({product_id})", json_body=body)
        return _format_product(resp.json())

    schedule_id, uom_id = dv.get_default_uom_and_schedule()
    body["defaultuomscheduleid@odata.bind"] = f"/uomschedules({schedule_id})"
    body["defaultuomid@odata.bind"] = f"/uoms({uom_id})"
    body["quantitydecimal"] = 2

    resp = dv.request("POST", "products", json_body=body)
    return _format_product(resp.json())


@router.post("/{sku}/publish", response_model=ProductResponse)
def publish_product(sku: str) -> ProductResponse:
    found = dv.request(
        "GET",
        f"products?$filter=productnumber eq '{sku}'&$select=productid",
        prefer_representation=False,
    ).json().get("value", [])

    if not found:
        raise HTTPException(status_code=404, detail=f"Product SKU '{sku}' not found.")

    product_id = found[0]["productid"]
    resp = dv.request(
        "PATCH",
        f"products({product_id})",
        json_body={
            "cds_catalog_status": int(CatalogStatus.PUBLISHED),
            "statecode": 0,
            "statuscode": 1,
        },
    )
    return _format_product(resp.json())


@router.get("", response_model=list[ProductResponse])
def list_published_products() -> list[ProductResponse]:
    select_cols = (
        "productid,productnumber,name,cds_product_version,cds_logo_url,"
        "cds_tooltip_summary,cds_tooltip_detail,cds_catalog_status,statecode"
    )
    records = dv.request(
        "GET",
        f"products?$filter=cds_catalog_status eq {int(CatalogStatus.PUBLISHED)}&$select={select_cols}",
        prefer_representation=False,
    ).json().get("value", [])
    return [_format_product(r) for r in records]
