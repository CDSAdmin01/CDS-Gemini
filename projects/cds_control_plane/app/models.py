from enum import IntEnum, Enum
from typing import Optional
from pydantic import BaseModel, Field, HttpUrl


class CatalogStatus(IntEnum):
    DRAFT = 715000000
    PUBLISHED = 715000001
    DEPRECATED = 715000002


class ProvisioningType(IntEnum):
    SHARED_SUBSCRIPTION = 715000000
    DEDICATED_DEPLOYMENT = 715000001
    HYBRID_CONNECTOR = 715000002


class IsolationTier(IntEnum):
    SHARED = 715000000
    DEDICATED = 715000001


class SyndicationScope(IntEnum):
    INTERNAL_ONLY = 715000000
    PARTNER_NETWORK = 715000001
    PUBLIC_MARKETPLACE = 715000002


class ProductUpsertRequest(BaseModel):
    sku: str = Field(..., min_length=3, max_length=100, description="Unique productnumber / SKU")
    name: str = Field(..., min_length=3, max_length=200)
    version: str = Field(default="1.0.0", pattern=r"^\d+\.\d+\.\d+$")
    logo_url: HttpUrl = Field(..., description="HTTPS URL to SVG or PNG product logo")
    logo_base64: Optional[str] = Field(
        default=None,
        description="Optional Base64-encoded PNG/JPG to populate Dataverse native entityimage"
    )
    tooltip_summary: str = Field(
        ..., max_length=250, description="Short hover tooltip for marketplace cards"
    )
    tooltip_detail: str = Field(
        ..., max_length=10000, description="Full Markdown tooltip with SLA, schema, and governance specs"
    )
    description: Optional[str] = Field(default=None, max_length=2000)
    catalog_status: CatalogStatus = CatalogStatus.DRAFT
    provisioning_type: ProvisioningType = ProvisioningType.SHARED_SUBSCRIPTION
    default_isolation_tier: IsolationTier = IsolationTier.SHARED
    syndication_scope: SyndicationScope = SyndicationScope.PUBLIC_MARKETPLACE


class ProductResponse(BaseModel):
    product_id: str
    sku: str
    name: str
    version: str
    logo_url: str
    tooltip_summary: str
    tooltip_detail: str
    catalog_status: str
    statecode: int


class CloudProvider(str, Enum):
    AWS = "AWS"
    AZURE = "Azure"


class EnvironmentProvisionRequest(BaseModel):
    client_account_id: str
    originating_order_id: Optional[str] = None
    environment_name: str
    cloud_provider: CloudProvider
    isolation_tier: str = Field(..., pattern="^(Shared|Dedicated)$")
    workspace_url: HttpUrl
    uc_catalog_name: str
    external_location_uri: str
