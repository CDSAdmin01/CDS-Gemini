"""
GovernanceFirst Global Unified Asset Registry & 100% Table-Driven Partner Lifecycle Engine.
Global Data Dictionary Architecture:
  - Single Global CDS Data Dictionary (CDS-DD-GLOBAL) across all Partners & Enterprise Clients.
  - All governance policies, security controls, DataItems, ComposedTables, and SolutionBundle
    Stage 4 provisioning blueprints (RBAC role, parity rights, back-end resources, technical onboarding WF)
    are persisted in relational tables and editable live via API/UI without code changes.
"""
import os
import sys
import json
import uuid
import hashlib
import smtplib
from email.message import EmailMessage
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sqlalchemy import (
    create_engine, Column, String, Integer, Boolean, DateTime, Text, JSON, ForeignKey, select, inspect, text
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from app.core.azure_assets import get_asset_db_dsn, upload_snapshot_blob, upload_raw_document

Base = declarative_base()

PRINCIPAL_ADMIN_IDENTITY = "pierre@ClearDataSolutionsinc.net"


class GovernancePolicy(Base):
    """Company-wide Data & Solution Governance Standards (Naming, Headings, Numerics, Masking, Retention, Solution Policies)."""
    __tablename__ = "gf_governance_policies"
    policy_id = Column(String(64), primary_key=True)
    policy_scope = Column(String(40), default="ELEMENT")  # ELEMENT, SOLUTION, GLOBAL
    category = Column(String(80), nullable=False)
    name = Column(String(200), nullable=False)
    rule_spec = Column(Text, nullable=False)
    enforcement_mode = Column(String(40), default="MANDATORY")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SecurityControl(Base):
    """Security ID definitions mapping data sensitivity to encryption, RBAC clearance, deterministic masking patterns, and vault rules."""
    __tablename__ = "gf_security_controls"
    security_id = Column(String(64), primary_key=True)
    classification_tier = Column(String(80), nullable=False)
    min_rbac_tier = Column(Integer, default=10)
    encryption_standard = Column(String(120), default="AES-256-GCM + TLS 1.3")
    masking_rule = Column(String(120), default="NONE")
    masking_pattern = Column(String(80), default="NONE")  # NONE, ROLE_SCOPED, PARTIAL_CONTACT, LAST_4_ONLY, FULL_REDACT_HASH
    audit_requirement = Column(String(120), default="IMMUTABLE_LEDGER")
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FundamentalDataElement(Base):
    """
    Canonical Unqualified Data Element Dictionary (1 -> Many Root).
    Strips domain prefixes (everything before the dot) so a primary key or attribute
    (e.g., 'legal_name', 'sales_order_id', 'tax_id_last4') is defined ONCE with governed
    UI Rendition CSS properties, and fans out 1 -> Many into qualified domain/table mappings.
    """
    __tablename__ = "gf_fundamental_elements"
    element_code = Column(String(120), primary_key=True)        # Unqualified canonical name (e.g., legal_name, sales_order_id)
    business_heading = Column(String(200), nullable=False)
    canonical_data_type = Column(String(60), default="string")
    policy_id = Column(String(64), default="POL-NAM-001")
    security_id = Column(String(64), default="SEC-COM-10")
    ui_component_type = Column(String(60), default="text_input")  # text_input, currency_badge, masked_secret, status_pill, date_picker, uuid_mono
    ui_css_class = Column(String(160), default="cds-field-standard")  # Approved tenant-renderable CSS class token
    ui_css_tokens = Column(JSON, default=dict)                  # Approved CSS style tokens e.g. {"fontFamily": "Consolas, monospace", "color": "#7dd3fc", "textAlign": "left"}
    status = Column(String(32), default="APPROVED")
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class DataItem(Base):
    __tablename__ = "gf_data_items"
    id = Column(String(64), primary_key=True)
    code = Column(String(120), unique=True, nullable=False)
    label = Column(String(200), nullable=False)
    data_type = Column(String(50), nullable=False)
    classification = Column(String(50), default="COMMERCIAL_RESTRICTED")
    policy_id = Column(String(64), default="POL-NAM-001")
    security_id = Column(String(64), default="SEC-COM-10")
    client_scope = Column(String(120), default="GLOBAL_CORE")
    masking_override = Column(String(80), default="INHERIT_SECURITY_ID")  # INHERIT_SECURITY_ID, NONE, PARTIAL_CONTACT, LAST_4_ONLY, FULL_REDACT_HASH
    source_system = Column(String(160), default="CDS_CANONICAL")       # Primary Source System (e.g., AdventureWorks2019, Salesforce, CDS_CANONICAL)
    source_column_name = Column(String(160), default="")               # Exact raw Source Column Name (e.g., SalesOrderID, SubTotal)
    source_data_type = Column(String(80), default="")                  # Exact raw Source SQL/Engine Type (e.g., money, nvarchar(25))
    source_mappings = Column(JSON, default=list)                       # Full multi-source lineage array [{source_system, source_column_name, source_data_type, batch_id, approved_at}]
    fundamental_element_code = Column(String(120), default="")         # Unqualified 1 -> Many root element (everything after the dot)
    ui_css_class = Column(String(160), default="cds-field-standard")  # Tenant-overridable approved UI CSS class
    ui_css_tokens = Column(JSON, default=dict)                         # Approved CSS rendition tokens (font, color, align, badge, padding)
    status = Column(String(32), default="APPROVED")
    validation_rule = Column(JSON, default=dict)
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class ComposedTable(Base):
    __tablename__ = "gf_composed_tables"
    id = Column(String(64), primary_key=True)
    code = Column(String(120), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    domain = Column(String(100), nullable=False)
    item_codes = Column(JSON, nullable=False)
    governance_tier = Column(Integer, default=10)
    policy_id = Column(String(64), default="POL-HDG-001")
    security_id = Column(String(64), default="SEC-COM-10")
    status = Column(String(32), default="APPROVED")
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SolutionBundle(Base):
    __tablename__ = "gf_solution_bundles"
    id = Column(String(64), primary_key=True)
    code = Column(String(120), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    persona_type = Column(String(64), nullable=False)
    table_codes = Column(JSON, nullable=False)
    required_agreements = Column(JSON, nullable=False)
    granted_rbac_tier = Column(Integer, default=10)
    security_id = Column(String(64), default="SEC-COM-10")
    policy_ids = Column(JSON, default=list)  # Global Solution Policies (e.g., ["POL-SOL-001", "POL-SOL-002", "POL-SOL-005"])
    entitlements = Column(JSON, default=dict)
    provisioning_blueprint = Column(JSON, default=dict)  # Table-driven Stage 4 RBAC, resources & technical onboarding WF
    status = Column(String(32), default="APPROVED")
    is_commercial_sku = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PartnerLeadInquiry(Base):
    __tablename__ = "gf_partner_lead_inquiries"
    id = Column(String(64), primary_key=True)
    full_name = Column(String(200), nullable=False)
    email = Column(String(200), nullable=False)
    phone = Column(String(80), default="")
    organization_name = Column(String(200), default="")
    linkedin_or_website = Column(String(300), default="")
    jurisdiction = Column(String(100), default="US-FL")
    territory_focus = Column(String(200), default="")
    interest_summary = Column(Text, default="")
    ad_channel = Column(String(100), default="DIRECT_WEB")
    campaign_id = Column(String(120), default="")
    ad_set_or_creative = Column(String(120), default="")
    utm_source = Column(String(100), default="")
    utm_medium = Column(String(100), default="")
    utm_campaign = Column(String(120), default="")
    referrer_partner_code = Column(String(64), default="")
    linkedin_job_title = Column(String(200), default="")
    registration_form_payload = Column(JSON, default=dict)
    raw_metadata = Column(JSON, default=dict)
    autoresponder_status = Column(String(60), default="QUEUED")
    autoresponder_message_id = Column(String(120), default="")
    autoresponder_snapshot_uri = Column(Text, default="")
    status = Column(String(50), default="STAGE_0_INBOUND_NEW")
    assigned_invite_token = Column(String(64), default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PartnerInvitation(Base):
    __tablename__ = "gf_partner_invitations"
    token = Column(String(64), primary_key=True)
    persona_type = Column(String(64), nullable=False)
    candidate_name = Column(String(200), nullable=False)
    organization_name = Column(String(200), default="")
    candidate_email = Column(String(200), nullable=False)
    jurisdiction = Column(String(100), default="US-FL")
    territory_focus = Column(String(200), default="")
    parent_partner_code = Column(String(64), default="")
    interview_notes = Column(Text, default="")
    issued_by = Column(String(120), default=PRINCIPAL_ADMIN_IDENTITY)
    status = Column(String(40), default="STAGE_1_ASSIGNED")
    workflow_id = Column(String(64), default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class OnboardingWorkflow(Base):
    __tablename__ = "gf_onboarding_workflows"
    id = Column(String(64), primary_key=True)
    bundle_code = Column(String(120), ForeignKey("gf_solution_bundles.code"), nullable=False)
    persona_type = Column(String(64), nullable=False)
    candidate_name = Column(String(200), nullable=False)
    candidate_email = Column(String(200), nullable=False)
    jurisdiction = Column(String(100), default="US-FL")
    stage = Column(String(50), default="STAGE_2_DOCS_SUBMITTED")
    intake_payload = Column(JSON, default=dict)
    legal_gate_status = Column(String(50), default="SUBMITTED_FOR_REVIEW")
    legal_artifact_uri = Column(Text, default="")
    legal_sha256 = Column(String(128), default="")
    attribution_id = Column(String(64), default="")
    granted_rbac_tier = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class GovernanceRequestDocument(Base):
    """Formal Governance Approval / Denial Document tied to a Strategic Corporate Benefit (ROI, Sales, Marketing, Customer, Compliance)."""
    __tablename__ = "gf_governance_request_documents"
    doc_id = Column(String(64), primary_key=True)              # e.g., GRD-2026-8A91C2
    request_type = Column(String(80), nullable=False)          # PARTNER_ONBOARDING_APPROVAL, STEP_3_5_REQUEUE, STEP_4_PROVISIONING, DD_ASSET_PROMOTION
    target_entity_id = Column(String(120), nullable=False)     # workflow_id, lead_id, or DataItem/Bundle code
    target_entity_label = Column(String(240), default="")
    requested_by = Column(String(120), nullable=False)
    business_justification = Column(Text, default="")
    corporate_benefit_category = Column(String(80), nullable=False)  # ROI_REVENUE_GROWTH, SALES_VELOCITY, MARKETING_REACH, CUSTOMER_SUCCESS, COMPLIANCE_IP_SHIELD
    expected_kpi_impact = Column(String(240), default="")
    decision_status = Column(String(40), default="PENDING_APPROVAL")  # PENDING_APPROVAL, APPROVED, REJECTED, REQUEUED_REMEDIATION
    decision_reason = Column(Text, default="")
    decided_by = Column(String(120), default="")
    decided_at_utc = Column(String(64), default="")
    supporting_doc_name = Column(String(260), default="")
    supporting_doc_uri = Column(Text, default="")
    supporting_doc_sha256 = Column(String(128), default="")
    document_sha256 = Column(String(128), default="")
    document_uri = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SourceConnectorConfig(Base):
    """Table-driven Connector Gateway definitions for SQL, Cloud Storage (AWS S3 / Azure ADLS), SaaS CRMs, and REST/OpenAPI APIs."""
    __tablename__ = "gf_source_connectors"
    connector_code = Column(String(80), primary_key=True)       # e.g., MSSQL_AZURE_SQL, REST_OPENAPI, AWS_S3_STORAGE, AZURE_BLOB_ADLS, SNOWFLAKE, POSTGRESQL, SALESFORCE_CRM, DATABRICKS_UNITY
    display_name = Column(String(200), nullable=False)
    connector_category = Column(String(60), nullable=False)     # RELATIONAL_SQL, CLOUD_OBJECT_STORAGE, API_REST_GRAPHQL, SAAS_CRM_ERP, CLOUD_DATA_WAREHOUSE
    default_namespace = Column(String(60), default="ext")
    supported_formats = Column(JSON, default=list)              # ["INFORMATION_SCHEMA_TSV", "CSV", "OPENAPI_JSON", "JSON_SCHEMA", "SQL_DDL"]
    auth_mechanism = Column(String(120), default="KEY_VAULT_SECRET_REF")
    connection_template = Column(JSON, default=dict)            # Table-driven config fields (endpoint_url, bucket_or_container, auth_header_secret, query_or_path)
    extraction_query_hint = Column(Text, default="")
    security_id = Column(String(64), default="SEC-COM-10")
    status = Column(String(32), default="APPROVED")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SchemaImportBatch(Base):
    """Raw Staged Schema Upload held for Steward Source -> Target mapping review before committing to CDS-DD-GLOBAL."""
    __tablename__ = "gf_schema_import_batches"
    batch_id = Column(String(64), primary_key=True)             # e.g., SCH-2026-8F21A9
    source_system = Column(String(200), nullable=False)
    original_filename = Column(String(260), default="pasted_schema.txt")
    raw_file_uri = Column(Text, default="")
    raw_file_sha256 = Column(String(128), default="")
    domain_namespace = Column(String(80), default="erp")
    target_table_code = Column(String(120), default="")
    target_table_name = Column(String(200), default="")
    target_domain = Column(String(100), default="ERP_INGESTION")
    client_scope = Column(String(120), default="GLOBAL_CORE")
    corporate_benefit_category = Column(String(80), default="CUSTOMER_SUCCESS")
    staged_mappings = Column(JSON, default=list)                # List of {row_num, include, source, target}
    status = Column(String(40), default="STAGED_PENDING_STEWARD")  # STAGED_PENDING_STEWARD, APPROVED_COMMITTED, REJECTED
    governance_doc_id = Column(String(64), default="")
    steward_notes = Column(Text, default="")
    uploaded_by = Column(String(120), default=PRINCIPAL_ADMIN_IDENTITY)
    reviewed_by = Column(String(120), default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    reviewed_at = Column(DateTime(timezone=True), nullable=True)


class WorkbenchModule(Base):
    """Table-driven Left-Rail Navigation & Authorization Registry for the Data Governance Workbench."""
    __tablename__ = "gf_workbench_modules"
    module_code = Column(String(80), primary_key=True)          # e.g., WB_IMPORT_GATEWAY, WB_STEWARD_REVIEW, WB_CREATE_TABLE, WB_CREATE_API, WB_CREATE_SEMANTIC, WB_GLOBAL_DD, WB_MAPPING_LAYER, WB_ADMIN_FUNNEL
    section_group = Column(String(80), default="INGEST_AND_GOVERN")
    sort_order = Column(Integer, default=10)
    title = Column(String(160), nullable=False)
    description = Column(Text, nullable=False)
    target_url = Column(String(240), nullable=False)            # Internal view route or external page URL
    view_pane_id = Column(String(80), default="")               # DOM pane ID when rendered inside /workbench multiform
    min_rbac_tier = Column(Integer, default=10)                 # Enforced RBAC gate (0, 10, 20, 25, 30)
    route_implemented = Column(Boolean, default=True)           # Enables link ONLY when display exists AND caller_rbac_tier >= min_rbac_tier
    requires_documentation = Column(Boolean, default=False)     # Table-driven flag forcing documentation + DRAFT creation before Approver finalization
    default_draft_status = Column(String(32), default="DRAFT")  # Initial lifecycle status when requires_documentation=True
    badge_label = Column(String(40), default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class ApiInterfaceSpec(Base):
    """Governed API Interface contracts composed directly from approved Global DataItems & ComposedTables."""
    __tablename__ = "gf_api_interfaces"
    api_code = Column(String(120), primary_key=True)            # e.g., api_partner_onboarding_v1, api_aw_sales_orders_v1
    name = Column(String(200), nullable=False)
    protocol = Column(String(40), default="REST_OPENAPI_3")     # REST_OPENAPI_3, GRAPHQL, WEBHOOK_EVENT
    http_method = Column(String(16), default="GET")
    endpoint_path = Column(String(240), nullable=False)
    source_table_code = Column(String(120), default="")
    exposed_item_codes = Column(JSON, default=list)             # Ordered list of DataItem codes exposed in payload
    auth_policy_id = Column(String(64), default="POL-SOL-001")
    security_id = Column(String(64), default="SEC-COM-10")
    enforce_dictionary_masking = Column(Boolean, default=True)
    status = Column(String(32), default="PENDING")
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SemanticModelSpec(Base):
    """Governed Semantic Layer & Analytics Models (Fact/Dimension entities, measures, grain, BI/AI bindings)."""
    __tablename__ = "gf_semantic_models"
    model_code = Column(String(120), primary_key=True)          # e.g., sem_partner_revenue_attribution, sem_enterprise_sales_star
    name = Column(String(200), nullable=False)
    domain = Column(String(100), default="EXECUTIVE_BI")
    grain_description = Column(String(240), default="")
    fact_table_code = Column(String(120), default="")
    dimension_table_codes = Column(JSON, default=list)
    measure_definitions = Column(JSON, default=list)            # [{name, expression, data_item_code, format}]
    attribute_item_codes = Column(JSON, default=list)
    policy_id = Column(String(64), default="POL-HDG-001")
    security_id = Column(String(64), default="SEC-COM-10")
    status = Column(String(32), default="PENDING")
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PartnerOperationalModule(Base):
    """Table-driven Left-Rail Navigation & Auth Registry for the Partner Operational Plane (/partners/team)."""
    __tablename__ = "gf_partner_op_modules"
    module_code = Column(String(80), primary_key=True)
    section_group = Column(String(80), default="1. COMMAND & TEAM")
    sort_order = Column(Integer, default=10)
    title = Column(String(160), nullable=False)
    description = Column(Text, nullable=False)
    view_pane_id = Column(String(80), default="")
    target_url = Column(String(240), default="")
    min_rbac_tier = Column(Integer, default=10)
    required_capability = Column(String(80), default="")         # e.g., CAN_RECRUIT, CAN_DELEGATE, CAN_INTERVIEW, CAN_EVALUATE_DEALS, CAN_APPROVE_DEALS
    route_implemented = Column(Boolean, default=True)
    badge_label = Column(String(40), default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PartnerDelegationGrant(Base):
    """Table-driven Authority & Capability Delegation from Principal or Managing Partner to a Delegate."""
    __tablename__ = "gf_partner_delegations"
    delegation_id = Column(String(64), primary_key=True)
    delegator_code = Column(String(64), nullable=False)          # e.g., CDS-PRINCIPAL-ROOT or CDS-TEAM-XXXXXX
    delegator_email = Column(String(200), nullable=False)
    delegate_code = Column(String(64), nullable=False)           # Target partner Attribution ID or email
    delegate_name = Column(String(200), default="")
    delegated_capabilities = Column(JSON, default=list)          # ["CAN_INTERVIEW", "CAN_RECRUIT", "CAN_SHARE_DOCS", "CAN_EVALUATE_DEALS", "CAN_APPROVE_DEALS"]
    max_deal_approval_usd = Column(Integer, default=50000)
    expires_at_utc = Column(String(64), default="")
    status = Column(String(32), default="ACTIVE")                # ACTIVE, REVOKED
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SelfLearningOption(Base):
    """Self-learning dropdown option registry that learns new user-entered values and ranks by usage frequency."""
    __tablename__ = "gf_self_learning_options"
    id = Column(String(64), primary_key=True)
    field_key = Column(String(80), nullable=False)               # e.g., industry_vertical, cloud_stack, deal_use_case, interview_recommendation, competency_tag
    option_value = Column(String(200), nullable=False)
    usage_count = Column(Integer, default=1)
    weight_score = Column(Integer, default=4)
    created_by = Column(String(120), default=PRINCIPAL_ADMIN_IDENTITY)
    last_used_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class JobInterviewQuestion(Base):
    """Table-driven Interview Questions mapped to the Advertised Job / Partner Track."""
    __tablename__ = "gf_job_interview_questions"
    question_code = Column(String(80), primary_key=True)         # e.g., Q_TEAM_BOOK_OF_BUSINESS, Q_ASSOC_EXEC_ACCESS, Q_TECH_SCHEMA_GOV, Q_ALL_GLASS_WALL
    job_track = Column(String(80), nullable=False)               # PARTNER_INDEPENDENT_TEAM, PARTNER_ASSOCIATE, CONTRACTOR, PARTNER_EMPLOYEE, ALL_TRACKS
    sort_order = Column(Integer, default=10)
    competency_dimension = Column(String(80), default="domain_expertise")  # domain_expertise, executive_network, governance_alignment, delivery_capacity
    question_text = Column(Text, nullable=False)
    expected_signal_keywords = Column(JSON, default=list)        # Keywords used by AI scorer to evaluate custom responses & interviewer notes
    status = Column(String(32), default="APPROVED")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PartnerInterviewSession(Base):
    """Structured Candidate Interview conducted directly inside the Partner Operational Plane."""
    __tablename__ = "gf_partner_interviews"
    interview_id = Column(String(64), primary_key=True)
    lead_id = Column(String(64), default="")
    sponsor_code = Column(String(64), nullable=False)
    interviewer_email = Column(String(200), nullable=False)
    candidate_name = Column(String(200), nullable=False)
    candidate_email = Column(String(200), nullable=False)
    organization_name = Column(String(200), default="")
    jurisdiction = Column(String(100), default="US-FL")
    industry_vertical = Column(String(160), default="")
    cloud_stack_focus = Column(String(160), default="")
    recommended_track = Column(String(80), default="PARTNER_INDEPENDENT_TEAM")
    interview_mode = Column(String(40), default="INTERVIEWER_LED")
    question_responses = Column(JSON, default=list)
    ai_scoring_breakdown = Column(JSON, default=dict)
    rubric_scores = Column(JSON, default=dict)                   # {domain_expertise: 1..5, executive_network: 1..5, governance_alignment: 1..5, delivery_capacity: 1..5}
    composite_score = Column(Integer, default=0)
    outcome = Column(String(40), default="RECOMMEND_APPROVE")    # RECOMMEND_APPROVE, HOLD_SECOND_ROUND, DECLINE
    interview_notes = Column(Text, default="")
    issued_invite_token = Column(String(64), default="")
    governance_doc_id = Column(String(64), default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PartnerSharedDocument(Base):
    """Bi-directional Document Sharing & Formal Acceptance Vault between Principal, Partners, and Candidates."""
    __tablename__ = "gf_partner_shared_docs"
    doc_id = Column(String(64), primary_key=True)
    owner_code = Column(String(64), nullable=False)
    recipient_code = Column(String(64), default="ALL_PARTNERS")
    title = Column(String(240), nullable=False)
    doc_category = Column(String(80), default="PLAYBOOK_COLLATERAL")  # PLAYBOOK_COLLATERAL, MSA_NDA_TEMPLATE, DEAL_PROPOSAL, INTERVIEW_PACKET
    file_name = Column(String(260), default="")
    file_uri = Column(Text, default="")
    file_sha256 = Column(String(128), default="")
    requires_acceptance = Column(Boolean, default=True)
    acceptance_status = Column(String(40), default="PENDING_ACCEPTANCE")  # PENDING_ACCEPTANCE, ACCEPTED, DECLINED
    accepted_by = Column(String(200), default="")
    accepted_at_utc = Column(String(64), default="")
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SiteConfig(Base):
    """Table 1: Site Environment Registry (site_id, site_type [STATIC, PRODUCTION, TEST], url)."""
    __tablename__ = "gf_sites"
    site_id = Column(String(80), primary_key=True)              # e.g., SITE_STATIC_PUBLIC, SITE_PRODUCTION, SITE_TEST_SANDBOX
    site_type = Column(String(40), nullable=False, default="PRODUCTION")  # STATIC, PRODUCTION, TEST
    url = Column(String(260), nullable=False, default="")       # Base URL (e.g., https://cleardatasolutionsinc.net or http://127.0.0.1:8000)
    site_name = Column(String(160), default="")
    sort_order = Column(Integer, default=10)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class CategoryConfig(Base):
    """Table 2: Top-Bar Navigation Categories (site_id, category_id, category_name, desc, target_url)."""
    __tablename__ = "gf_categories"
    category_id = Column(String(80), primary_key=True)          # e.g., CAT_PUBLIC_PORTAL, CAT_PARTNER_CHANNEL, CAT_DEALS_PROD, CAT_DATA_GOV, CAT_ADMIN_PLANE
    site_id = Column(String(80), ForeignKey("gf_sites.site_id"), nullable=False, default="SITE_PRODUCTION")
    category_name = Column(String(160), nullable=False)
    desc = Column(Text, default="")
    target_url = Column(String(240), default="")
    sort_order = Column(Integer, default=10)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class SubCategoryConfig(Base):
    """Table 3: Hover Dropdown Sub-Categories (renamed from FunctionCategory: sub_category_id, category_id, sub_category_name, target_url, desc)."""
    __tablename__ = "gf_sub_categories"
    sub_category_id = Column(String(80), primary_key=True)      # e.g., SUB_PUBLIC_STATIC, SUB_TEAM_DELEGATION, SUB_INTERVIEWS_DOCS, SUB_DEAL_LIFECYCLE, SUB_DATA_GOVERNANCE, SUB_ADMIN_CONTROL
    category_id = Column(String(80), ForeignKey("gf_categories.category_id"), nullable=False, default="CAT_PARTNER_CHANNEL")
    sub_category_name = Column(String(160), nullable=False)
    target_url = Column(String(240), default="")
    desc = Column(Text, default="")
    plane_scope = Column(String(60), default="ALL_PLANES")
    sort_order = Column(Integer, default=10)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FunctionalityItem(Base):
    """Table 4: Universal Screen/Form Functionalities (sub_category_id, screen or form = Functionality, desc, target_url)."""
    __tablename__ = "gf_functionalities"
    functionality_id = Column(String(80), primary_key=True)     # e.g., FN_PUBLIC_APPLY, FN_POP_TEAM, FN_POP_DEALS, FN_POP_APPROVALS, FN_ADMIN_CONSOLE
    sub_category_id = Column(String(80), ForeignKey("gf_sub_categories.sub_category_id"), nullable=False)
    category_id = Column(String(80), default="CAT_PARTNER_OPS")  # Legacy v0.8.0 NOT NULL compatibility column synced from parent Sub-Category
    functionality_name = Column(String(160), nullable=False)    # Screen or Form Name = Functionality
    screen_type = Column(String(40), default="SCREEN")          # SCREEN, FORM, MODAL_DRAWER, STATIC_PAGE, API_VIEW
    target_url = Column(String(240), nullable=False)          # URL route or #pane anchor
    view_pane_id = Column(String(80), default="")
    desc = Column(Text, default="")
    is_public = Column(Boolean, default=False)                  # True for public/static screens visible without login
    badge_label = Column(String(40), default="")
    sort_order = Column(Integer, default=10)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class UserFunctionalityGrant(Base):
    """Table 5: User-to-Functionality Entitlement Join Table (functionality_id, user_id)."""
    __tablename__ = "gf_user_functionalities"
    id = Column(String(64), primary_key=True)
    functionality_id = Column(String(80), ForeignKey("gf_functionalities.functionality_id"), nullable=False)
    user_id = Column(String(200), nullable=False)               # Email, Attribution ID (e.g., CDS-PRINCIPAL-ROOT, CDS-TEAM-...), or '*' for all authenticated users
    access_level = Column(String(40), default="FULL_ACCESS")    # FULL_ACCESS, READ_ONLY, APPROVER
    granted_by = Column(String(200), default=PRINCIPAL_ADMIN_IDENTITY)
    status = Column(String(32), default="ACTIVE")               # ACTIVE, REVOKED
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class CorporateBenefitConfig(Base):
    """Table-driven Strategic Corporate Benefit Lookup Table (gf_corporate_benefits)."""
    __tablename__ = "gf_corporate_benefits"
    benefit_code = Column(String(80), primary_key=True)
    sort_order = Column(Integer, default=10)
    label = Column(String(160), nullable=False)
    description = Column(Text, default="")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PersonaTrackConfig(Base):
    """Table-driven Partner, Contractor & Client Persona Track Lookup Table (gf_persona_tracks)."""
    __tablename__ = "gf_persona_tracks"
    persona_code = Column(String(80), primary_key=True)
    sort_order = Column(Integer, default=10)
    display_label = Column(String(160), nullable=False)
    attribution_prefix = Column(String(16), default="PTR")
    default_bundle_code = Column(String(120), default="")
    default_benefit_code = Column(String(80), default="ROI_REVENUE_GROWTH")
    can_recruit_downline = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class CapabilityCatalogConfig(Base):
    """Table-driven RBAC & Delegation Capability Lookup Table (gf_capabilities)."""
    __tablename__ = "gf_capabilities"
    capability_code = Column(String(80), primary_key=True)
    sort_order = Column(Integer, default=10)
    display_label = Column(String(160), nullable=False)
    min_default_rbac_tier = Column(Integer, default=20)
    is_delegatable = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True)
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class DealStatusConfig(Base):
    """Table-driven Deal Lifecycle Status & Governance Rule Lookup Table (gf_deal_statuses)."""
    __tablename__ = "gf_deal_statuses"
    status_code = Column(String(50), primary_key=True)          # e.g., DRAFT, APPROVED, IN_PRODUCTION, CANCEL
    display_label = Column(String(120), nullable=False)
    sort_order = Column(Integer, default=10)
    badge_style = Column(String(32), default="p-warn")           # p-warn, p-core, p-ok, p-bad, p-team
    is_system_default = Column(Boolean, default=False)
    allows_parameter_edits = Column(Boolean, default=False)    # True ONLY for DRAFT (enforces draft-only editability)
    requires_management_authority = Column(Boolean, default=True)
    reveals_production_telemetry = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    description = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class DealEvaluationRecord(Base):
    """
    Enterprise Deal Registration, Multi-Dimensional Evaluation (MEDDPICC + Governance Fit + Margin + Strategic Value),
    and Two-Tier Approval Escalation (Partner Review -> Higher-Up Executive Approval).
    """
    __tablename__ = "gf_deal_evaluations"
    deal_id = Column(String(64), primary_key=True)
    sponsor_code = Column(String(64), nullable=False)
    submitted_by = Column(String(200), nullable=False)
    client_name = Column(String(200), nullable=False)
    industry_vertical = Column(String(160), default="")
    deal_use_case = Column(String(200), default="")
    estimated_acv_usd = Column(Integer, default=120000)
    estimated_margin_pct = Column(Integer, default=45)
    legacy_stack_profile = Column(String(160), default="")
    # Research-backed MEDDPICC + GovernanceFit scoring dimensions (1-5 each)
    evaluation_criteria = Column(JSON, default=dict)             # {economic_buyer: 1..5, pain_urgency: 1..5, governance_fit: 1..5, technical_feasibility: 1..5, competitive_moat: 1..5}
    composite_score = Column(Integer, default=0)                 # Weighted 0-100 score
    risk_flags = Column(JSON, default=list)
    recommended_action = Column(String(60), default="")          # FAST_TRACK_APPROVE, CONDITIONAL_REVIEW, HIGH_RISK_ESCALATE
    status = Column(String(50), default="SUBMITTED_FOR_EVALUATION")  # SUBMITTED_FOR_EVALUATION, EVALUATED_ESCALATED_HIGHER_UP, APPROVED_ACTIVE, REJECTED
    evaluator_notes = Column(Text, default="")
    evaluated_by = Column(String(200), default="")
    projected_annual_benefit_usd = Column(Integer, default=457000)
    payback_months = Column(String(24), default="1.2")
    buyer_confirmed = Column(Boolean, default=False)
    buyer_confirmed_by = Column(String(200), default="")
    buyer_confirmed_at_utc = Column(String(64), default="")
    buyer_notes = Column(Text, default="")
    supporting_reports_url = Column(Text, default="")
    dashboard_url = Column(Text, default="")
    exceptions_url = Column(Text, default="")
    pending_enhancements_url = Column(Text, default="")
    realized_annual_benefit_usd = Column(Integer, default=0)
    roi_deviation_status = Column(String(40), default="ON_TRACK")  # ON_TRACK, DEVIATION_WARNING, CRITICAL_DEVIATION
    gemini_review_payload = Column(JSON, default=dict)             # Structured Gemini qualification scorecard {verdict, confidence_score, rationale, strengths, red_flags, next_steps, reviewer_engine}
    gemini_recommendation_disposition = Column(String(40), default="PENDING_DISPOSITION")  # PENDING_DISPOSITION, ACCEPTED_RECOMMENDATION, REJECTED_RECOMMENDATION
    gemini_disposition_by = Column(String(200), default="")
    gemini_disposition_notes = Column(Text, default="")
    higher_up_decision_by = Column(String(200), default="")
    higher_up_notes = Column(Text, default="")
    governance_doc_id = Column(String(64), default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class EconomicValueBenchmark(Base):
    """Table-driven Total Annual Economic Value & Pricing Anchor Benchmarks by Enterprise Cohort."""
    __tablename__ = "gf_economic_value_benchmarks"
    category_code = Column(String(80), primary_key=True)          # e.g., EV_GOV_HEADCOUNT, EV_LEGACY_TOOLS, EV_FINOPS_COMPUTE
    sort_order = Column(Integer, default=10)
    cost_category = Column(String(160), nullable=False)
    mid_market_annual_usd = Column(Integer, default=0)           # 500–2,000 employees
    large_enterprise_annual_usd = Column(Integer, default=0)     # 2,000–5,000+ employees
    rationale = Column(Text, default="")
    status = Column(String(32), default="APPROVED")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class RoiLeakageRule(Base):
    """Table-driven ROI Leakage Formula & Automated Solution Recommendation Rule."""
    __tablename__ = "gf_roi_leakage_rules"
    rule_code = Column(String(80), primary_key=True)            # e.g., LEAK_AI_FINOPS, LEAK_SCHEMA_REWORK, LEAK_COMPLIANCE_AUDIT, LEAK_LEGACY_ERP
    category_label = Column(String(160), nullable=False)
    leakage_driver_desc = Column(Text, nullable=False)
    formula_factor = Column(String(80), nullable=False)        # AI_SPEND_WASTE, ENG_REWORK_HOURS, AUDIT_COMPLIANCE_DRAG, LEGACY_SPRAWL_TAX
    multiplier_pct = Column(Integer, default=45)
    recommended_solution_code = Column(String(120), nullable=False)
    recommended_solution_name = Column(String(200), nullable=False)
    target_subscription_annual_usd = Column(Integer, default=48000)
    expected_capture_pct = Column(Integer, default=75)
    deployment_days = Column(Integer, default=14)
    status = Column(String(32), default="APPROVED")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PartnerRoiDiagnostic(Base):
    """Partner-Led Client ROI Leakage Diagnostic & Prescribed Automated Solution Record."""
    __tablename__ = "gf_roi_diagnostics"
    diag_id = Column(String(64), primary_key=True)
    sponsor_code = Column(String(64), nullable=False)
    conducted_by = Column(String(200), nullable=False)
    client_name = Column(String(200), nullable=False)
    industry_vertical = Column(String(160), default="")
    current_stack = Column(String(160), default="")
    data_eng_headcount = Column(Integer, default=4)
    monthly_cloud_ai_spend_usd = Column(Integer, default=25000)
    manual_governance_hrs_mo = Column(Integer, default=120)
    unmanaged_tables_count = Column(Integer, default=350)
    selected_symptoms = Column(JSON, default=list)
    leakage_breakdown = Column(JSON, default=list)
    total_annual_leakage_usd = Column(Integer, default=0)
    projected_annual_savings_usd = Column(Integer, default=0)
    recommended_solutions = Column(JSON, default=list)
    recommended_acv_usd = Column(Integer, default=120000)
    projected_roi_multiple = Column(String(24), default="4.0x")
    payback_months = Column(String(24), default="2.5")
    desired_outcome_summary = Column(Text, default="")
    promoted_deal_id = Column(String(64), default="")
    governance_doc_id = Column(String(64), default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))




class DynamicWorkflowDefinition(Base):
    """Named, Reusable Dynamic Workflow Catalog (selectable in dropdowns across CTA, Queue & Onboarding)."""
    __tablename__ = "gf_dynamic_wf_definitions"
    workflow_code = Column(String(80), primary_key=True)         # e.g., APPLICATION_WF, PARTNERONBOARDING_WF, TEAM_LEAD_APP_WF
    display_name = Column(String(200), nullable=False)
    phase_role = Column(String(40), default="PHASE_1_APPLICATION")  # PHASE_1_APPLICATION or PHASE_2_ONBOARDING
    next_workflow_code = Column(String(80), default="")          # Auto-launches this workflow when all required items complete (e.g. PARTNERONBOARDING_WF)
    description = Column(Text, default="")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class DynamicWorkflowItemTemplate(Base):
    """Table-driven Configurable Steps/Items for APPLICATION_WF and PARTNERONBOARDING_WF (supports adding custom items live)."""
    __tablename__ = "gf_dynamic_wf_templates"
    item_code = Column(String(80), primary_key=True)             # e.g., APP_CTA_CAPTURE, APP_LINKEDIN_SCREEN, APP_INTERVIEW_INVITE, APP_INTERVIEW_EVAL, ONB_FRM_001, ONB_NDA_TAX, ONB_VAULT_SEAL, ONB_PROVISION
    workflow_type = Column(String(40), nullable=False)           # APPLICATION_WF or PARTNERONBOARDING_WF
    sort_order = Column(Integer, default=10)
    title = Column(String(200), nullable=False)
    description = Column(Text, default="")
    action_url_template = Column(String(240), default="")        # Optional screen link e.g. /partners/registration-form?lead_id={lead_id}
    is_required = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class DynamicWorkflowInstance(Base):
    """Live Workflow Run per Applicant/Partner tracking APPLICATION_WF -> auto-handoff to PARTNERONBOARDING_WF."""
    __tablename__ = "gf_dynamic_wf_instances"
    wf_instance_id = Column(String(64), primary_key=True)        # e.g., DWF-2026-XXXXXX
    lead_id = Column(String(64), nullable=False)
    applicant_name = Column(String(200), nullable=False)
    business_name = Column(String(200), default="")
    email = Column(String(200), nullable=False)
    linkedin_job_title = Column(String(200), default="")
    trigger_source = Column(String(80), default="CTA_JOIN_CDS_PARTNER")  # CTA_JOIN_CDS_PARTNER, LINKEDIN_APP_SUBMITTED, ADMIN_QUEUE
    active_workflow_type = Column(String(40), default="APPLICATION_WF")  # APPLICATION_WF -> PARTNERONBOARDING_WF -> COMPLETED
    application_wf_status = Column(String(40), default="IN_PROGRESS")    # IN_PROGRESS, COMPLETED_HANDED_OFF, REJECTED
    onboarding_wf_status = Column(String(40), default="NOT_STARTED")     # NOT_STARTED, IN_PROGRESS, COMPLETED
    items_state = Column(JSON, default=list)                     # List of {item_code, workflow_type, sort_order, title, description, action_url, is_required, status [PENDING|COMPLETED|SKIPPED], completed_by, completed_at_utc, notes}
    onboarding_workflow_id = Column(String(64), default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AuditLedger(Base):
    __tablename__ = "gf_audit_ledger"
    id = Column(String(64), primary_key=True)
    workflow_id = Column(String(64), nullable=False)
    actor = Column(String(120), nullable=False)
    action = Column(String(120), nullable=False)
    details = Column(JSON, default=dict)
    snapshot_uri = Column(Text, default="")
    recorded_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


_ACTIVE_BACKEND = "UNINITIALIZED"


def get_engine_and_session():
    global _ACTIVE_BACKEND
    dsn, source = get_asset_db_dsn()
    if dsn.startswith("sqlite"):
        from sqlalchemy import event
        _ACTIVE_BACKEND = source
        engine = create_engine(
            dsn,
            connect_args={"check_same_thread": False, "timeout": 30},
            pool_pre_ping=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_smb_pragmas(dbapi_conn, _conn_rec):
            cur = dbapi_conn.cursor()
            try:
                cur.execute("PRAGMA busy_timeout=30000;")
                cur.execute("PRAGMA journal_mode=DELETE;")
                cur.execute("PRAGMA synchronous=NORMAL;")
            finally:
                cur.close()
    else:
        try:
            engine = create_engine(dsn, pool_pre_ping=True, connect_args={"connect_timeout": 8})
            with engine.connect() as conn:
                conn.exec_driver_sql("SELECT 1")
            _ACTIVE_BACKEND = f"AZURE_POSTGRES ({source})"
        except Exception as exc:
            fallback_path = _REPO_ROOT / "data" / "governancefirst_assets_local.db"
            fallback_path.parent.mkdir(parents=True, exist_ok=True)
            _ACTIVE_BACKEND = f"LOCAL_SQLITE_FALLBACK ({type(exc).__name__})"
            engine = create_engine(f"sqlite:///{fallback_path.as_posix()}", connect_args={"check_same_thread": False})

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return engine, SessionLocal


def _ensure_schema_columns(engine) -> None:
    """Safely migrates existing SQLite/Postgres tables with new governance and blueprint columns without data loss."""
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    alter_stmts = []

    if "gf_partner_lead_inquiries" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_partner_lead_inquiries")}
        if "linkedin_job_title" not in cols:
            alter_stmts.append("ALTER TABLE gf_partner_lead_inquiries ADD COLUMN linkedin_job_title VARCHAR(200) DEFAULT ''")
        if "registration_form_payload" not in cols:
            alter_stmts.append("ALTER TABLE gf_partner_lead_inquiries ADD COLUMN registration_form_payload JSON DEFAULT '{}'")

    if "gf_functionalities" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_functionalities")}
        if "sub_category_id" not in cols:
            alter_stmts.append("ALTER TABLE gf_functionalities ADD COLUMN sub_category_id VARCHAR(80) DEFAULT 'SUB_TEAM_DELEGATION'")
            if "category_id" in cols:
                alter_stmts.append("UPDATE gf_functionalities SET sub_category_id = category_id WHERE sub_category_id IS NULL OR sub_category_id = '' OR sub_category_id = 'SUB_TEAM_DELEGATION'")
        if "category_id" not in cols:
            alter_stmts.append("ALTER TABLE gf_functionalities ADD COLUMN category_id VARCHAR(80) DEFAULT 'CAT_PARTNER_OPS'")
        else:
            alter_stmts.append("UPDATE gf_functionalities SET category_id = COALESCE((SELECT category_id FROM gf_sub_categories WHERE sub_category_id = gf_functionalities.sub_category_id), 'CAT_PARTNER_OPS') WHERE category_id IS NULL OR category_id = ''")

    if "gf_governance_policies" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_governance_policies")}
        if "policy_scope" not in cols:
            alter_stmts.append("ALTER TABLE gf_governance_policies ADD COLUMN policy_scope VARCHAR(40) DEFAULT 'ELEMENT'")

    if "gf_security_controls" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_security_controls")}
        if "masking_pattern" not in cols:
            alter_stmts.append("ALTER TABLE gf_security_controls ADD COLUMN masking_pattern VARCHAR(80) DEFAULT 'NONE'")

    if "gf_data_items" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_data_items")}
        if "masking_override" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN masking_override VARCHAR(80) DEFAULT 'INHERIT_SECURITY_ID'")
        if "policy_id" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN policy_id VARCHAR(64) DEFAULT 'POL-NAM-001'")
        if "security_id" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN security_id VARCHAR(64) DEFAULT 'SEC-COM-10'")
        if "client_scope" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN client_scope VARCHAR(120) DEFAULT 'GLOBAL_CORE'")
        if "source_system" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN source_system VARCHAR(160) DEFAULT 'CDS_CANONICAL'")
        if "source_column_name" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN source_column_name VARCHAR(160) DEFAULT ''")
        if "source_data_type" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN source_data_type VARCHAR(80) DEFAULT ''")
        if "source_mappings" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN source_mappings JSON DEFAULT '[]'")
        if "fundamental_element_code" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN fundamental_element_code VARCHAR(120) DEFAULT ''")
        if "ui_css_class" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN ui_css_class VARCHAR(160) DEFAULT 'cds-field-standard'")
        if "ui_css_tokens" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN ui_css_tokens JSON DEFAULT '{}'")
        if "status" not in cols:
            alter_stmts.append("ALTER TABLE gf_data_items ADD COLUMN status VARCHAR(32) DEFAULT 'APPROVED'")

    if "gf_composed_tables" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_composed_tables")}
        if "policy_id" not in cols:
            alter_stmts.append("ALTER TABLE gf_composed_tables ADD COLUMN policy_id VARCHAR(64) DEFAULT 'POL-HDG-001'")
        if "security_id" not in cols:
            alter_stmts.append("ALTER TABLE gf_composed_tables ADD COLUMN security_id VARCHAR(64) DEFAULT 'SEC-COM-10'")
        if "status" not in cols:
            alter_stmts.append("ALTER TABLE gf_composed_tables ADD COLUMN status VARCHAR(32) DEFAULT 'APPROVED'")

    if "gf_governance_request_documents" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_governance_request_documents")}
        if "supporting_doc_name" not in cols:
            alter_stmts.append("ALTER TABLE gf_governance_request_documents ADD COLUMN supporting_doc_name VARCHAR(260) DEFAULT ''")
        if "supporting_doc_uri" not in cols:
            alter_stmts.append("ALTER TABLE gf_governance_request_documents ADD COLUMN supporting_doc_uri TEXT DEFAULT ''")
        if "supporting_doc_sha256" not in cols:
            alter_stmts.append("ALTER TABLE gf_governance_request_documents ADD COLUMN supporting_doc_sha256 VARCHAR(128) DEFAULT ''")

    if "gf_workbench_modules" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_workbench_modules")}
        if "requires_documentation" not in cols:
            alter_stmts.append("ALTER TABLE gf_workbench_modules ADD COLUMN requires_documentation BOOLEAN DEFAULT 0")
        if "default_draft_status" not in cols:
            alter_stmts.append("ALTER TABLE gf_workbench_modules ADD COLUMN default_draft_status VARCHAR(32) DEFAULT 'DRAFT'")

    if "gf_self_learning_options" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_self_learning_options")}
        if "weight_score" not in cols:
            alter_stmts.append("ALTER TABLE gf_self_learning_options ADD COLUMN weight_score INTEGER DEFAULT 4")

    if "gf_partner_interviews" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_partner_interviews")}
        if "lead_id" not in cols:
            alter_stmts.append("ALTER TABLE gf_partner_interviews ADD COLUMN lead_id VARCHAR(64) DEFAULT ''")
        if "interview_mode" not in cols:
            alter_stmts.append("ALTER TABLE gf_partner_interviews ADD COLUMN interview_mode VARCHAR(40) DEFAULT 'INTERVIEWER_LED'")
        if "question_responses" not in cols:
            alter_stmts.append("ALTER TABLE gf_partner_interviews ADD COLUMN question_responses JSON DEFAULT '[]'")
        if "ai_scoring_breakdown" not in cols:
            alter_stmts.append("ALTER TABLE gf_partner_interviews ADD COLUMN ai_scoring_breakdown JSON DEFAULT '{}'")

    if "gf_deal_evaluations" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_deal_evaluations")}
        if "projected_annual_benefit_usd" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN projected_annual_benefit_usd INTEGER DEFAULT 457000")
        if "payback_months" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN payback_months VARCHAR(24) DEFAULT '1.2'")
        if "buyer_confirmed" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN buyer_confirmed BOOLEAN DEFAULT 0")
        if "buyer_confirmed_by" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN buyer_confirmed_by VARCHAR(200) DEFAULT ''")
        if "buyer_confirmed_at_utc" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN buyer_confirmed_at_utc VARCHAR(64) DEFAULT ''")
        if "buyer_notes" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN buyer_notes TEXT DEFAULT ''")
        if "supporting_reports_url" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN supporting_reports_url TEXT DEFAULT ''")
        if "dashboard_url" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN dashboard_url TEXT DEFAULT ''")
        if "exceptions_url" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN exceptions_url TEXT DEFAULT ''")
        if "pending_enhancements_url" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN pending_enhancements_url TEXT DEFAULT ''")
        if "realized_annual_benefit_usd" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN realized_annual_benefit_usd INTEGER DEFAULT 0")
        if "roi_deviation_status" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN roi_deviation_status VARCHAR(40) DEFAULT 'ON_TRACK'")
        if "gemini_review_payload" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN gemini_review_payload JSON DEFAULT '{}'")
        if "gemini_recommendation_disposition" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN gemini_recommendation_disposition VARCHAR(40) DEFAULT 'PENDING_DISPOSITION'")
        if "gemini_disposition_by" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN gemini_disposition_by VARCHAR(200) DEFAULT ''")
        if "gemini_disposition_notes" not in cols:
            alter_stmts.append("ALTER TABLE gf_deal_evaluations ADD COLUMN gemini_disposition_notes TEXT DEFAULT ''")

    if "gf_solution_bundles" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("gf_solution_bundles")}
        if "policy_ids" not in cols:
            alter_stmts.append("ALTER TABLE gf_solution_bundles ADD COLUMN policy_ids JSON DEFAULT '[]'")
        if "security_id" not in cols:
            alter_stmts.append("ALTER TABLE gf_solution_bundles ADD COLUMN security_id VARCHAR(64) DEFAULT 'SEC-COM-10'")
        if "status" not in cols:
            alter_stmts.append("ALTER TABLE gf_solution_bundles ADD COLUMN status VARCHAR(32) DEFAULT 'APPROVED'")
        if "provisioning_blueprint" not in cols:
            alter_stmts.append("ALTER TABLE gf_solution_bundles ADD COLUMN provisioning_blueprint JSON DEFAULT '{}'")

    if alter_stmts:
        with engine.begin() as conn:
            for stmt in alter_stmts:
                conn.execute(text(stmt))


SEED_GOVERNANCE_POLICIES = [
    {
        "policy_id": "POL-NAM-001",
        "policy_scope": "ELEMENT",
        "category": "NAMING_CONVENTION",
        "name": "Canonical Dot-Namespace & Snake_Case Standard",
        "rule_spec": "All DataItem codes must follow '<domain>.<snake_case_attribute>' (lowercase ASCII, max 64 chars, no spaces/camelCase). Composed tables use 'tbl_<domain>_<entity>'; Solution bundles use 'bundle_<track>'.",
        "enforcement_mode": "MANDATORY",
    },
    {
        "policy_id": "POL-HDG-001",
        "policy_scope": "ELEMENT",
        "category": "HEADINGS_STANDARD",
        "name": "Business Title Case & Export Column Heading Standard",
        "rule_spec": "UI labels, CSV/Parquet export headers, and executive report headings must use Title Case without abbreviations unless ISO/IRS standard (e.g., 'TIN / EIN', 'SHA-256', 'RBAC').",
        "enforcement_mode": "MANDATORY",
    },
    {
        "policy_id": "POL-NUM-001",
        "policy_scope": "ELEMENT",
        "category": "NUMERICS_HANDLING",
        "name": "Financial Precision, Currency & Identifier Numerics Standard",
        "rule_spec": "Monetary/commission values use exact DECIMAL(18,4) with ISO-4217 currency code; percentages store as DECIMAL(7,4); numeric identifiers (TIN/EIN last-4, Zip, Account digits, Governance Tiers) store as zero-padded STRING/INT without floating-point coercion.",
        "enforcement_mode": "MANDATORY",
    },
    {
        "policy_id": "POL-SEC-001",
        "policy_scope": "ELEMENT",
        "category": "PII_MASKING",
        "name": "PII & Financial Last-4 Redaction Standard",
        "rule_spec": "Tax IDs and bank routing/account numbers must be truncated to last-4 digits at ingestion; full values are never persisted in plaintext tables or logs, and read APIs enforce dictionary masking patterns.",
        "enforcement_mode": "MANDATORY",
    },
    {
        "policy_id": "POL-LEG-001",
        "policy_scope": "GLOBAL",
        "category": "LEGAL_RETENTION",
        "name": "Cryptographic SHA-256 Vaulting & 7-Year Compliance Retention",
        "rule_spec": "Executed NDAs, W-9/W-8BEN tax forms, and MSAs require SHA-256 fingerprint generation upon upload, immutable Stage 3 lock seal, and 7-year WORM-ready retention in ADLS Gen2.",
        "enforcement_mode": "MANDATORY",
    },
    {
        "policy_id": "POL-SOL-001",
        "policy_scope": "SOLUTION",
        "category": "GLASS_WALL_IP_ISOLATION",
        "name": "Commercial Glass Wall & Technical Pre-Sales Isolation Policy",
        "rule_spec": "External commercial partner bundles are strictly isolated from source repositories, internal architecture blueprints, and raw client tenants; technical pre-sales escalates exclusively through vetted CDS staff queues.",
        "enforcement_mode": "MANDATORY",
    },
    {
        "policy_id": "POL-SOL-002",
        "policy_scope": "SOLUTION",
        "category": "DUAL_ARTIFACT_GATE",
        "name": "Mandatory Dual-Artifact Legal & Tax Unlock Gate",
        "rule_spec": "No partner or contractor SolutionBundle may unlock Step 4 RBAC entitlements, Attribution IDs, or payout rails until both a countersigned legal agreement and verified tax form are sealed in Step 3.",
        "enforcement_mode": "MANDATORY",
    },
    {
        "policy_id": "POL-SOL-003",
        "policy_scope": "SOLUTION",
        "category": "DEAL_ATTRIBUTION_PROTECTION",
        "name": "90-Day Deal Registration & Multi-Tier Override Protection",
        "rule_spec": "Registered enterprise opportunities remain attributed to the originating Partner Attribution ID (CDS-...) for 90 days; multi-tier team overrides calculate exclusively from tbl_team_hierarchy.",
        "enforcement_mode": "MANDATORY",
    },
    {
        "policy_id": "POL-SOL-004",
        "policy_scope": "SOLUTION",
        "category": "TENANT_ISOLATION_CMEK",
        "name": "Enterprise Client Tenant Isolation & Key Vault Boundary Policy",
        "rule_spec": "Every Enterprise Client SolutionBundle provisions an isolated metadata namespace, dedicated ADLS Gen2 container prefix, and Key Vault secret boundary with zero cross-tenant data mixing.",
        "enforcement_mode": "MANDATORY",
    },
    {
        "policy_id": "POL-SOL-005",
        "policy_scope": "SOLUTION",
        "category": "SANDBOX_PORTABILITY_SNAPSHOT",
        "name": "CSP Sandbox Portability & Immutable Snapshot Parity Policy",
        "rule_spec": "Every provisioned SolutionBundle must emit an immutable JSON state snapshot to asset-snapshots upon Step 4 activation so full environment recovery is portable across Azure subscriptions.",
        "enforcement_mode": "MANDATORY",
    },
]

SEED_SECURITY_CONTROLS = [
    {
        "security_id": "SEC-PUB-00",
        "classification_tier": "PUBLIC_CATALOG",
        "min_rbac_tier": 0,
        "encryption_standard": "TLS 1.3 in transit",
        "masking_rule": "NONE",
        "masking_pattern": "NONE",
        "audit_requirement": "STANDARD_ACCESS_LOG",
        "description": "Publicly publishable metadata, campaign landing pages, and catalog definitions.",
    },
    {
        "security_id": "SEC-COM-10",
        "classification_tier": "COMMERCIAL_RESTRICTED",
        "min_rbac_tier": 10,
        "encryption_standard": "AES-256-GCM at rest + TLS 1.3",
        "masking_rule": "ROLE_SCOPED",
        "masking_pattern": "ROLE_SCOPED",
        "audit_requirement": "IMMUTABLE_LEDGER",
        "description": "Commercial partner territory, attribution codes, and deal registration attributes.",
    },
    {
        "security_id": "SEC-PII-20",
        "classification_tier": "PII_PROTECTED",
        "min_rbac_tier": 20,
        "encryption_standard": "AES-256-GCM + Key Vault Managed Secrets",
        "masking_rule": "PARTIAL_EMAIL_PHONE_MASK",
        "masking_pattern": "PARTIAL_CONTACT",
        "audit_requirement": "IMMUTABLE_LEDGER + EXPORT_TRACE",
        "description": "Personal signatory identity, direct contact details, and compliance profile records.",
    },
    {
        "security_id": "SEC-FIN-25",
        "classification_tier": "FINANCIAL_TAX_SENSITIVE",
        "min_rbac_tier": 25,
        "encryption_standard": "AES-256-GCM + ADLS Gen2 Private Container",
        "masking_rule": "LAST_4_ONLY (POL-SEC-001)",
        "masking_pattern": "LAST_4_ONLY",
        "audit_requirement": "IMMUTABLE_LEDGER + SHA256_SEAL",
        "description": "IRS W-9/W-8BEN/W-4 tax documents, TIN/EIN last-4, and ACH/Wire settlement destinations.",
    },
    {
        "security_id": "SEC-LEG-30",
        "classification_tier": "LEGAL_GOVERNANCE_VAULT",
        "min_rbac_tier": 30,
        "encryption_standard": "AES-256-GCM + SHA-256 Immutable Vault Seal",
        "masking_rule": "ADMIN_ONLY_DOWNLOAD",
        "masking_pattern": "FULL_REDACT_HASH",
        "audit_requirement": "STAGE_3_LOCK_SEAL + 7YR_RETENTION",
        "description": "Countersigned Mutual NDAs, IP Assignment Agreements, MSAs, and Enterprise Tenant specs.",
    },
]

SEED_DATA_ITEMS = [
    {"code": "entity.legal_name", "label": "Full Legal Name / Entity Name", "data_type": "string", "classification": "PII_STANDARD", "policy_id": "POL-NAM-001", "security_id": "SEC-PII-20", "client_scope": "GLOBAL_CORE", "description": "Primary legal signatory or corporate entity name."},
    {"code": "entity.dba_organization", "label": "Organization / Practice DBA Name", "data_type": "string", "classification": "COMMERCIAL", "policy_id": "POL-HDG-001", "security_id": "SEC-COM-10", "client_scope": "GLOBAL_CORE", "description": "Operating advisory practice or enterprise trade name."},
    {"code": "entity.primary_email", "label": "Primary Business Email", "data_type": "email", "classification": "PII_STANDARD", "policy_id": "POL-NAM-001", "security_id": "SEC-PII-20", "client_scope": "GLOBAL_CORE", "description": "Verified business email used for onboarding tokens and autoresponders."},
    {"code": "entity.phone", "label": "Direct Phone / WhatsApp", "data_type": "string", "classification": "PII_STANDARD", "policy_id": "POL-NUM-001", "security_id": "SEC-PII-20", "client_scope": "GLOBAL_CORE", "description": "E.164 formatted direct contact number."},
    {"code": "entity.jurisdiction", "label": "Territory / State / Country Location", "data_type": "jurisdiction", "classification": "COMPLIANCE", "policy_id": "POL-NAM-001", "security_id": "SEC-COM-10", "client_scope": "GLOBAL_CORE", "description": "ISO-3166 country/state code determining tax & legal venue."},
    {"code": "compliance.tax_classification", "label": "Tax Form Type (W-9 / W-8BEN / W-8BEN-E / W-4)", "data_type": "enum", "classification": "COMPLIANCE", "policy_id": "POL-HDG-001", "security_id": "SEC-FIN-25", "client_scope": "GLOBAL_CORE", "description": "IRS tax withholding classification form type."},
    {"code": "compliance.tax_id_last4", "label": "TIN / EIN / SSN (Last 4 Digits)", "data_type": "string", "classification": "FINANCIAL", "policy_id": "POL-NUM-001", "security_id": "SEC-FIN-25", "client_scope": "GLOBAL_CORE", "description": "Zero-padded 4-digit numeric identifier stored as string per POL-NUM-001."},
    {"code": "compliance.tax_doc_uri", "label": "Uploaded Tax Document (Vault URI + SHA-256)", "data_type": "document_ref", "classification": "COMPLIANCE", "policy_id": "POL-LEG-001", "security_id": "SEC-FIN-25", "client_scope": "GLOBAL_CORE", "description": "ADLS Gen2 URI and SHA-256 hash of executed tax form."},
    {"code": "payout.method", "label": "Payout Method (ACH / Wire / Wise / Payroll)", "data_type": "enum", "classification": "FINANCIAL", "policy_id": "POL-HDG-001", "security_id": "SEC-FIN-25", "client_scope": "GLOBAL_CORE", "description": "Authorized commission or payroll settlement rail."},
    {"code": "payout.account_summary", "label": "Masked Payout Destination & Currency", "data_type": "string", "classification": "FINANCIAL", "policy_id": "POL-NUM-001", "security_id": "SEC-FIN-25", "client_scope": "GLOBAL_CORE", "description": "Masked account reference paired with ISO-4217 currency code."},
    {"code": "payout.commission_rate_pct", "label": "Commission / Override Rate (%)", "data_type": "decimal(7,4)", "classification": "FINANCIAL", "policy_id": "POL-NUM-001", "security_id": "SEC-FIN-25", "client_scope": "GLOBAL_CORE", "description": "Exact fixed-point percentage rate (DECIMAL 7,4) governing partner payouts."},
    {"code": "sales.territory_focus", "label": "Target Industry / Vertical Focus", "data_type": "string", "classification": "COMMERCIAL", "policy_id": "POL-HDG-001", "security_id": "SEC-COM-10", "client_scope": "GLOBAL_CORE", "description": "Assigned industry vertical and regional market focus."},
    {"code": "sales.parent_partner_code", "label": "Sponsoring Team Partner Code", "data_type": "string", "classification": "COMMERCIAL", "policy_id": "POL-NAM-001", "security_id": "SEC-COM-10", "client_scope": "GLOBAL_CORE", "description": "Parent attribution handle linking associate reps to a Team-Building Partner."},
    {"code": "gov.glass_wall_policy_ack", "label": "Commercial Sales IP Governance Policy Acknowledgment", "data_type": "boolean", "classification": "GOVERNANCE_GATE", "policy_id": "POL-LEG-001", "security_id": "SEC-LEG-30", "client_scope": "GLOBAL_CORE", "description": "Binding attestation to CDS Glass Wall & Non-Circumvention rules."},
    {"code": "gov.mutual_nda_signed", "label": "Uploaded Signed Mutual NDA & IP Agreement (Vault URI + SHA-256)", "data_type": "document_ref", "classification": "LEGAL_GATE", "policy_id": "POL-LEG-001", "security_id": "SEC-LEG-30", "client_scope": "GLOBAL_CORE", "description": "Countersigned legal agreement locked at Step 3 with SHA-256 seal."},
    {"code": "client.cloud_stack_age", "label": "Legacy Stack Profile & AI Readiness Scope", "data_type": "string", "classification": "TENANT_SPEC", "policy_id": "POL-HDG-001", "security_id": "SEC-LEG-30", "client_scope": "GLOBAL_CORE", "description": "Enterprise client legacy database/ERP profile and AI modernization scope."},
    {"code": "client.azure_tenant_id", "label": "Target Cloud Tenant Identifier", "data_type": "string", "classification": "TENANT_SPEC", "policy_id": "POL-NAM-001", "security_id": "SEC-LEG-30", "client_scope": "GLOBAL_CORE", "description": "UUID of client Microsoft Entra / Azure tenant."},
]

SEED_COMPOSED_TABLES = [
    {
        "code": "tbl_entity_identity",
        "name": "Partner / Entity Identity & Territory Profile",
        "domain": "IDENTITY",
        "item_codes": ["entity.legal_name", "entity.dba_organization", "entity.primary_email", "entity.phone", "entity.jurisdiction", "sales.territory_focus"],
        "governance_tier": 10,
        "policy_id": "POL-NAM-001",
        "security_id": "SEC-PII-20",
        "description": "Core canonical identity and territory record across all partner and client personas.",
    },
    {
        "code": "tbl_tax_and_payout",
        "name": "Tax Compliance & Commission Payout Setup",
        "domain": "FINANCE_TAX",
        "item_codes": ["compliance.tax_classification", "compliance.tax_id_last4", "compliance.tax_doc_uri", "payout.method", "payout.account_summary", "payout.commission_rate_pct"],
        "governance_tier": 10,
        "policy_id": "POL-NUM-001",
        "security_id": "SEC-FIN-25",
        "description": "IRS tax documentation and fixed-point commission settlement profile.",
    },
    {
        "code": "tbl_ip_glass_wall_gate",
        "name": "Executed Mutual NDA & IP Governance Gate",
        "domain": "LEGAL_GOVERNANCE",
        "item_codes": ["gov.glass_wall_policy_ack", "gov.mutual_nda_signed"],
        "governance_tier": 10,
        "policy_id": "POL-LEG-001",
        "security_id": "SEC-LEG-30",
        "description": "Mandatory legal execution gate sealed in Step 3 prior to back-end provisioning.",
    },
    {
        "code": "tbl_team_hierarchy",
        "name": "Multi-Tier Partner Team & Override Attribution",
        "domain": "CHANNEL_OPS",
        "item_codes": ["sales.parent_partner_code", "payout.commission_rate_pct"],
        "governance_tier": 15,
        "policy_id": "POL-NUM-001",
        "security_id": "SEC-COM-10",
        "description": "Parent-child partner hierarchy and multi-tier commission override attribution.",
    },
    {
        "code": "tbl_enterprise_tenant_spec",
        "name": "Enterprise Client Modernization & Cloud Spec",
        "domain": "DELIVERY",
        "item_codes": ["client.cloud_stack_age", "client.azure_tenant_id", "gov.mutual_nda_signed"],
        "governance_tier": 30,
        "policy_id": "POL-HDG-001",
        "security_id": "SEC-LEG-30",
        "description": "Enterprise client cloud tenant federation and legacy modernization metadata.",
    },
]

SEED_SOLUTION_BUNDLES = [
    {
        "code": "bundle_partner_employee",
        "name": "Partner as Employee (W-2 Internal AE / Delivery)",
        "persona_type": "PARTNER_EMPLOYEE",
        "table_codes": ["tbl_entity_identity", "tbl_tax_and_payout", "tbl_ip_glass_wall_gate"],
        "required_agreements": ["Employee_Confidentiality_IP_Agreement_FL", "W4_Payroll_Packet"],
        "granted_rbac_tier": 30,
        "security_id": "SEC-LEG-30",
        "policy_ids": ["POL-SOL-002", "POL-SOL-005", "POL-LEG-001"],
        "entitlements": {"principal_parity": True, "internal_crm_access": True, "presales_escalation_access": True, "subscription_fee_waived": True, "subscription_promo_code": "PROMO-FEE-WAIVED-2026", "subscription_promo_label": "Partner Subscription Fee Waived (Promotional Launch Offer)"},
        "provisioning_blueprint": {
            "rbac_role": "CDS_PRINCIPAL_STAFF_PARITY",
            "rbac_authority_owner": PRINCIPAL_ADMIN_IDENTITY,
            "principal_parity_rights": [
                "Full Internal Control Plane, CRM Pipeline & Proposal Engine",
                "Direct Architecture Scoping & SOW Builder",
            ],
            "backend_resources": [
                {"resource": "Internal Control Plane & CRM Pipeline", "scope": "Full opportunity, proposal, and client lifecycle access", "status": "PROVISIONED"},
                {"resource": "Entra ID / Corporate Workspace Identity", "scope": "Internal @ClearDataSolutionsinc.net SSO & Teams channels", "status": "PROVISIONED"},
                {"resource": "Solutions Architect Pre-Sales Desk", "scope": "Direct internal architecture scoping & SOW builder", "status": "PROVISIONED"},
            ],
            "technical_onboarding_workflow": [
                {"step": 1, "task": "Entra ID SSO, MFA & Corporate Email Provisioning", "owner": "CDS IT / Automated"},
                {"step": 2, "task": "GovernanceFirst™ Control Plane & Proposal Engine Training", "owner": PRINCIPAL_ADMIN_IDENTITY},
                {"step": 3, "task": "Territory Quota & Active Account Handoff", "owner": "CDS Leadership"},
            ],
        },
        "is_commercial_sku": True,
    },
    {
        "code": "bundle_partner_independent_team",
        "name": "Independent Partner — Team Building & Practice Lead",
        "persona_type": "PARTNER_INDEPENDENT_TEAM",
        "table_codes": ["tbl_entity_identity", "tbl_tax_and_payout", "tbl_team_hierarchy", "tbl_ip_glass_wall_gate"],
        "required_agreements": ["Mutual_Partner_NDA_FL", "Independent_Partner_Team_Override_Agreement_FL", "W9_or_W8BENE_Tax_Form"],
        "granted_rbac_tier": 30,
        "security_id": "SEC-LEG-30",
        "policy_ids": ["POL-SOL-001", "POL-SOL-002", "POL-SOL-003", "POL-SOL-005"],
        "entitlements": {"principal_parity": True, "team_building_enabled": True, "sub_partner_invite_code": True, "deal_registration": True, "co_sell_collateral": True, "subscription_fee_waived": True, "subscription_promo_code": "PROMO-FEE-WAIVED-2026", "subscription_promo_label": "Partner Subscription Fee Waived (Promotional Launch Offer)"},
        "provisioning_blueprint": {
            "rbac_role": "CDS_PRINCIPAL_MANAGING_PARTNER_PARITY",
            "rbac_authority_owner": PRINCIPAL_ADMIN_IDENTITY,
            "principal_parity_rights": [
                "Full Executive Control Plane & Deal Registration Vault Access",
                "Team-Building Authority: Generate Sub-Partner & Associate Invite Tokens",
                "Multi-Tier Commission Override & Attribution Ledger",
                "Direct Solutions Architect Pre-Sales Escalation Desk",
            ],
            "backend_resources": [
                {"resource": "Partner Attribution & Override Ledger", "scope": "Parent Attribution ID + Sub-Partner Invite Generator (Principal Parity)", "status": "PROVISIONED"},
                {"resource": "Enterprise Deal Registration Vault", "scope": "Protected 90-day opportunity lock & commission tracking", "status": "PROVISIONED"},
                {"resource": "GovernanceFirst™ Executive & Solution Suite", "scope": "Executive Briefs, ROI Calculators & Co-Sell Workspace", "status": "PROVISIONED"},
                {"resource": "Vetted Technical Pre-Sales Escalation Queue", "scope": "Direct booking into CDS Principal Architect desk", "status": "PROVISIONED"},
            ],
            "technical_onboarding_workflow": [
                {"step": 1, "task": "Activate Parent Attribution ID & Sub-Partner Recruitment Link", "owner": "Partner / Automated"},
                {"step": 2, "task": "Control Plane & Deal Registration Walkthrough (30 min)", "owner": PRINCIPAL_ADMIN_IDENTITY},
                {"step": 3, "task": "Commercial Governance & Technical Escalation Protocol Briefing", "owner": "CDS Governance Lead"},
                {"step": 4, "task": "Register First Target Account in Deal Vault", "owner": "Managing Partner"},
            ],
        },
        "is_commercial_sku": True,
    },
    {
        "code": "bundle_partner_associate",
        "name": "Associate Partner (Referral / Outbound Affiliate / SDR)",
        "persona_type": "PARTNER_ASSOCIATE",
        "table_codes": ["tbl_entity_identity", "tbl_tax_and_payout", "tbl_team_hierarchy", "tbl_ip_glass_wall_gate"],
        "required_agreements": ["Mutual_NDA_FL", "Associate_Referral_IP_NonCircumvention_FL", "W9_or_W8BEN_Tax_Form"],
        "granted_rbac_tier": 10,
        "security_id": "SEC-COM-10",
        "policy_ids": ["POL-SOL-001", "POL-SOL-002", "POL-SOL-003", "POL-SOL-005"],
        "entitlements": {"approved_collateral_only": True, "lead_registration_portal": True, "technical_presales_routing": "VETTED_STAFF_QUEUE", "subscription_fee_waived": True, "subscription_promo_code": "PROMO-FEE-WAIVED-2026", "subscription_promo_label": "Partner Subscription Fee Waived (Promotional Launch Offer)"},
        "provisioning_blueprint": {
            "rbac_role": "CDS_ASSOCIATE_PARTNER_TIER_10",
            "rbac_authority_owner": PRINCIPAL_ADMIN_IDENTITY,
            "principal_parity_rights": [
                "Personal Attribution ID & Protected Lead Registration",
                "Approved Outbound & Executive Sales Briefs",
            ],
            "backend_resources": [
                {"resource": "Personal Referral Attribution Handle", "scope": "Single-tier outbound & referral tracking code", "status": "PROVISIONED"},
                {"resource": "Lead Submission & Qualification Intake", "scope": "Submit qualified discovery leads for CDS vetting", "status": "PROVISIONED"},
                {"resource": "Approved Outbound Sales Briefs", "scope": "Approved executive pitch decks & campaign collateral", "status": "PROVISIONED"},
            ],
            "technical_onboarding_workflow": [
                {"step": 1, "task": "Verify Personal Attribution ID & Outbound Messaging Guardrails", "owner": "Partner / Automated"},
                {"step": 2, "task": "ICP & Discovery Qualification Handoff Briefing", "owner": "CDS Channel Ops"},
                {"step": 3, "task": "Submit First Qualified Prospect Lead", "owner": "Associate Partner"},
            ],
        },
        "is_commercial_sku": True,
    },
    {
        "code": "bundle_onboard_contractor",
        "name": "Vetted Technical Contractor / Delivery Architect",
        "persona_type": "CONTRACTOR",
        "table_codes": ["tbl_entity_identity", "tbl_tax_and_payout", "tbl_ip_glass_wall_gate"],
        "required_agreements": ["Mutual_NDA_FL", "Work_Made_For_Hire_IP_Assignment_FL", "W9_or_W8BEN_Tax_Form"],
        "granted_rbac_tier": 20,
        "security_id": "SEC-PII-20",
        "policy_ids": ["POL-SOL-002", "POL-SOL-005", "POL-LEG-001"],
        "entitlements": {"scoped_repo_access": True, "presales_seminar_authorized": True, "subscription_fee_waived": True, "subscription_promo_code": "PROMO-FEE-WAIVED-2026", "subscription_promo_label": "Partner Subscription Fee Waived (Promotional Launch Offer)"},
        "provisioning_blueprint": {
            "rbac_role": "CDS_TECHNICAL_DELIVERY_TIER_20",
            "rbac_authority_owner": PRINCIPAL_ADMIN_IDENTITY,
            "principal_parity_rights": [
                "Scoped Repository & Azure Staging Environment Access",
                "Pre-Sales Technical Briefing Authorization",
            ],
            "backend_resources": [
                {"resource": "Scoped GitHub / Azure DevOps Repositories", "scope": "Least-privilege branch access for assigned delivery modules", "status": "PROVISIONED"},
                {"resource": "Azure Sandbox & GovernanceFirst™ Staging Tenant", "scope": "Non-production deployment & validation environment", "status": "PROVISIONED"},
                {"resource": "Pre-Sales Technical Seminar Clearance", "scope": "Authorized to co-present technical architecture briefings", "status": "PROVISIONED"},
            ],
            "technical_onboarding_workflow": [
                {"step": 1, "task": "SSH / Entra ID Conditional Access & Repo Scoping", "owner": "CDS DevSecOps"},
                {"step": 2, "task": "GovernanceFirst™ Data Dictionary & Schema Architecture Review", "owner": PRINCIPAL_ADMIN_IDENTITY},
                {"step": 3, "task": "Sandbox Environment Smoke Test & First Sprint Assignment", "owner": "Delivery Lead"},
            ],
        },
        "is_commercial_sku": True,
    },
    {
        "code": "bundle_onboard_client",
        "name": "Enterprise Client — GovernanceFirst™ Tenant",
        "persona_type": "CLIENT",
        "table_codes": ["tbl_entity_identity", "tbl_enterprise_tenant_spec"],
        "required_agreements": ["Master_Subscription_Agreement_FL", "Data_Processing_Addendum"],
        "granted_rbac_tier": 30,
        "security_id": "SEC-LEG-30",
        "policy_ids": ["POL-SOL-004", "POL-SOL-005", "POL-LEG-001"],
        "entitlements": {"tenant_data_dictionary": True, "automated_tier_deployment": True},
        "provisioning_blueprint": {
            "rbac_role": "CDS_ENTERPRISE_TENANT_ADMIN_TIER_30",
            "rbac_authority_owner": PRINCIPAL_ADMIN_IDENTITY,
            "principal_parity_rights": [
                "Dedicated GovernanceFirst™ Tenant Control Plane",
                "Customer-Isolated ADLS Gen2 & Key Vault Namespace",
            ],
            "backend_resources": [
                {"resource": "Dedicated GovernanceFirst™ Tenant Control Plane", "scope": "Isolated metadata dictionary, lineage & policy rules", "status": "PROVISIONED"},
                {"resource": "ADLS Gen2 & Key Vault Secret Namespace", "scope": "Customer-isolated storage containers & CMEK/KV bindings", "status": "PROVISIONED"},
                {"resource": "Automated Tier Modernization Pipeline", "scope": "Schema ingestion, legacy stack assessment & AI readiness", "status": "PROVISIONED"},
            ],
            "technical_onboarding_workflow": [
                {"step": 1, "task": "Azure Tenant ID Federation & Service Principal Handshake", "owner": "Client Cloud Admin + CDS"},
                {"step": 2, "task": "Legacy Stack Metadata & Data Dictionary Ingestion", "owner": "CDS Delivery Team"},
                {"step": 3, "task": "Governance Gate & AI Readiness Baseline Sign-Off", "owner": "Executive Sponsor"},
            ],
        },
        "is_commercial_sku": True,
    },
]


SEED_SOURCE_CONNECTORS = [
    {
        "connector_code": "MSSQL_AZURE_SQL",
        "display_name": "SQL Server / Azure SQL Database",
        "connector_category": "RELATIONAL_SQL",
        "default_namespace": "mssql",
        "supported_formats": ["INFORMATION_SCHEMA_TSV", "CSV", "SQL_DDL", "JSON"],
        "auth_mechanism": "ENTRA_ID_OR_KEY_VAULT_DSN",
        "connection_template": {"server_host": "tcp:your-server.database.windows.net,1433", "database": "AdventureWorks2019", "secret_ref": "kv://cds-kv/mssql-readonly-dsn"},
        "extraction_query_hint": "SELECT DISTINCT COLUMN_NAME, IS_NULLABLE, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, CHARACTER_OCTET_LENGTH, NUMERIC_PRECISION, NUMERIC_PRECISION_RADIX, NUMERIC_SCALE, DATETIME_PRECISION FROM INFORMATION_SCHEMA.COLUMNS",
        "security_id": "SEC-COM-10",
        "status": "APPROVED",
    },
    {
        "connector_code": "REST_OPENAPI",
        "display_name": "REST API / OpenAPI 3.x / Swagger / JSON Schema",
        "connector_category": "API_REST_GRAPHQL",
        "default_namespace": "api",
        "supported_formats": ["OPENAPI_3_JSON", "JSON_SCHEMA", "SAMPLE_JSON_PAYLOAD", "CSV"],
        "auth_mechanism": "OAUTH2_CLIENT_CREDENTIALS_OR_BEARER_KV",
        "connection_template": {"base_url": "https://api.partner-system.com/v2", "spec_or_endpoint_path": "/openapi.json", "auth_secret_ref": "kv://cds-kv/rest-api-bearer-token"},
        "extraction_query_hint": "Paste an OpenAPI 3.x / Swagger JSON spec, a JSON Schema object (properties), or a sample JSON API response payload—properties and nested types are flattened automatically.",
        "security_id": "SEC-COM-10",
        "status": "APPROVED",
    },
    {
        "connector_code": "AWS_S3_STORAGE",
        "display_name": "AWS S3 Bucket (Parquet / JSON / CSV Landing Zone)",
        "connector_category": "CLOUD_OBJECT_STORAGE",
        "default_namespace": "s3_raw",
        "supported_formats": ["JSON_SCHEMA", "SAMPLE_JSON_PAYLOAD", "CSV", "TSV"],
        "auth_mechanism": "AWS_IAM_STS_ROLE_ARN_KV",
        "connection_template": {"bucket_uri": "s3://enterprise-datalake-bronze/orders/", "region": "us-east-1", "iam_role_secret_ref": "kv://cds-kv/aws-s3-read-role"},
        "extraction_query_hint": "Upload a CSV/JSON file from S3 or paste an AWS Glue / S3 object schema export.",
        "security_id": "SEC-COM-10",
        "status": "APPROVED",
    },
    {
        "connector_code": "AZURE_BLOB_ADLS",
        "display_name": "Azure Blob Storage / ADLS Gen2 (OneLake / Parquet)",
        "connector_category": "CLOUD_OBJECT_STORAGE",
        "default_namespace": "adls",
        "supported_formats": ["JSON_SCHEMA", "SAMPLE_JSON_PAYLOAD", "CSV", "TSV"],
        "auth_mechanism": "MANAGED_IDENTITY_OR_SAS_KV",
        "connection_template": {"storage_account": "cdsassetsprod", "container_path": "bronze/erp-ingest/", "auth_mode": "AZURE_MANAGED_IDENTITY"},
        "extraction_query_hint": "Connects natively via Azure Managed Identity or ADLS Gen2 container URI; upload/paste CSV, Parquet schema JSON, or sample payload.",
        "security_id": "SEC-COM-10",
        "status": "APPROVED",
    },
    {
        "connector_code": "POSTGRESQL_CLOUD",
        "display_name": "PostgreSQL / Azure Flexible Server / Supabase",
        "connector_category": "RELATIONAL_SQL",
        "default_namespace": "pg",
        "supported_formats": ["INFORMATION_SCHEMA_TSV", "CSV", "SQL_DDL", "JSON"],
        "auth_mechanism": "KEY_VAULT_POSTGRES_URI",
        "connection_template": {"host": "cds-pg-prod.postgres.database.azure.com", "database": "core_ops", "secret_ref": "kv://cds-kv/pg-readonly-uri"},
        "extraction_query_hint": 'SELECT column_name AS "COLUMN_NAME", is_nullable AS "IS_NULLABLE", data_type AS "DATA_TYPE", character_maximum_length AS "CHARACTER_MAXIMUM_LENGTH", numeric_precision AS "NUMERIC_PRECISION", numeric_scale AS "NUMERIC_SCALE" FROM information_schema.columns WHERE table_schema = \'public\'',
        "security_id": "SEC-COM-10",
        "status": "APPROVED",
    },
    {
        "connector_code": "SNOWFLAKE_DW",
        "display_name": "Snowflake Cloud Data Warehouse",
        "connector_category": "CLOUD_DATA_WAREHOUSE",
        "default_namespace": "sf_dw",
        "supported_formats": ["INFORMATION_SCHEMA_TSV", "CSV", "SQL_DDL", "JSON"],
        "auth_mechanism": "KEY_PAIR_JWT_KEY_VAULT",
        "connection_template": {"account": "xy12345.us-east-1", "warehouse": "COMPUTE_WH", "database": "ENTERPRISE_DW", "secret_ref": "kv://cds-kv/snowflake-pk"},
        "extraction_query_hint": "SELECT COLUMN_NAME, IS_NULLABLE, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, CHARACTER_OCTET_LENGTH, NUMERIC_PRECISION, NUMERIC_PRECISION_RADIX, NUMERIC_SCALE, DATETIME_PRECISION FROM INFORMATION_SCHEMA.COLUMNS",
        "security_id": "SEC-COM-10",
        "status": "APPROVED",
    },
    {
        "connector_code": "DATABRICKS_UNITY",
        "display_name": "Databricks Unity Catalog / Delta Lake",
        "connector_category": "CLOUD_DATA_WAREHOUSE",
        "default_namespace": "dbx",
        "supported_formats": ["INFORMATION_SCHEMA_TSV", "CSV", "JSON_SCHEMA", "JSON"],
        "auth_mechanism": "ENTRA_OIDC_OR_PAT_KV",
        "connection_template": {"workspace_url": "https://adb-000000000000.azuredatabricks.net", "catalog": "main", "secret_ref": "kv://cds-kv/dbx-token"},
        "extraction_query_hint": "SELECT column_name AS COLUMN_NAME, is_nullable AS IS_NULLABLE, data_type AS DATA_TYPE, character_maximum_length AS CHARACTER_MAXIMUM_LENGTH, numeric_precision AS NUMERIC_PRECISION, numeric_scale AS NUMERIC_SCALE FROM system.information_schema.columns",
        "security_id": "SEC-COM-10",
        "status": "APPROVED",
    },
    {
        "connector_code": "SALESFORCE_CRM",
        "display_name": "Salesforce CRM (sObject Describe API)",
        "connector_category": "SAAS_CRM_ERP",
        "default_namespace": "sfdc",
        "supported_formats": ["OPENAPI_3_JSON", "JSON_SCHEMA", "CSV"],
        "auth_mechanism": "OAUTH2_CONNECTED_APP_KV",
        "connection_template": {"instance_url": "https://yourorg.my.salesforce.com", "sobject": "Opportunity", "secret_ref": "kv://cds-kv/sfdc-oauth"},
        "extraction_query_hint": "Paste Salesforce sObject Describe JSON (fields array with name, type, length, precision, scale, nillable) or CSV export.",
        "security_id": "SEC-COM-10",
        "status": "APPROVED",
    },
]



SEED_WORKBENCH_MODULES = [
    {
        "module_code": "WB_GLOBAL_DD",
        "section_group": "1. DATA DICTIONARY & LINEAGE",
        "sort_order": 10,
        "title": "Canonical Data Dictionary (1 -> Many)",
        "description": "Unqualified Data Elements (no domain prefix, zero duplicate keys) with Tenant UI Rendition CSS.",
        "target_url": "/dictionary#pane-dictionary",
        "view_pane_id": "pane-dictionary",
        "min_rbac_tier": 0,
        "route_implemented": True,
        "badge_label": "1 -> MANY",
    },
    {
        "module_code": "WB_MAPPING_SCREEN",
        "section_group": "1. DATA DICTIONARY & LINEAGE",
        "sort_order": 20,
        "title": "Qualified Mapping Layer (Source -> Target)",
        "description": "1 -> Many fan-out linking Fundamental Elements to qualified targets, upstream source columns & masking.",
        "target_url": "/dictionary#pane-mapping",
        "view_pane_id": "pane-mapping",
        "min_rbac_tier": 0,
        "route_implemented": True,
        "badge_label": "LINEAGE",
    },
    {
        "module_code": "WB_MAPPING_LAYER",
        "section_group": "1. DATA DICTIONARY & LINEAGE",
        "sort_order": 30,
        "title": "Approved Mapping Layer (Raw JSON)",
        "description": "Machine-readable Source -> Target contract for ADF, dbt, Snowflake/Fabric DW & Data Science.",
        "target_url": "/api/v1/registry/mapping-layer",
        "view_pane_id": "",
        "min_rbac_tier": 10,
        "route_implemented": True,
        "badge_label": "JSON",
    },
    {
        "module_code": "WB_POLICIES",
        "section_group": "2. GOVERNANCE & SECURITY",
        "sort_order": 40,
        "title": "Company Governance Policies",
        "description": "Naming, Headings, Numerics, PII Redaction, Legal Retention & Glass Wall Solution standards.",
        "target_url": "/dictionary#pane-policies",
        "view_pane_id": "pane-policies",
        "min_rbac_tier": 0,
        "route_implemented": True,
        "badge_label": "POLICIES",
    },
    {
        "module_code": "WB_SECURITY_CONTROLS",
        "section_group": "2. GOVERNANCE & SECURITY",
        "sort_order": 50,
        "title": "Security ID Controls & Masking",
        "description": "Classification tiers, minimum RBAC clearance levels, encryption standards & deterministic masking.",
        "target_url": "/dictionary#pane-security",
        "view_pane_id": "pane-security",
        "min_rbac_tier": 10,
        "route_implemented": True,
        "badge_label": "SEC-ID",
    },
    {
        "module_code": "WB_COMPOSED_TABLES",
        "section_group": "3. DOMAIN TABLES & BUNDLES",
        "sort_order": 60,
        "title": "Composed Domain Tables",
        "description": "Inspect logical domain schemas (tbl_*), member DataItems, lifecycle status & bundle consumers.",
        "target_url": "/dictionary#pane-tables",
        "view_pane_id": "pane-tables",
        "min_rbac_tier": 10,
        "route_implemented": True,
        "badge_label": "TABLES",
    },
    {
        "module_code": "WB_SOLUTION_BUNDLES",
        "section_group": "3. DOMAIN TABLES & BUNDLES",
        "sort_order": 70,
        "title": "Solution Bundles & Blueprints",
        "description": "Commercial & enterprise persona SKUs, Stage 4 RBAC parity blueprints & promo fee waivers.",
        "target_url": "/dictionary#pane-bundles",
        "view_pane_id": "pane-bundles",
        "min_rbac_tier": 10,
        "route_implemented": True,
        "badge_label": "SKUS",
    },
    {
        "module_code": "WB_ADD_ELEMENT",
        "section_group": "4. INGESTION & STEWARD",
        "sort_order": 80,
        "title": "Register Single Data Element",
        "description": "Create a DRAFT DataItem with mandatory justification & supporting docs for Approver sign-off.",
        "target_url": "/dictionary#pane-add-item",
        "view_pane_id": "pane-add-item",
        "min_rbac_tier": 20,
        "route_implemented": True,
        "requires_documentation": True,
        "default_draft_status": "DRAFT",
        "badge_label": "DRAFT + DOC",
    },
    {
        "module_code": "WB_IMPORT_GATEWAY",
        "section_group": "4. INGESTION & STEWARD",
        "sort_order": 90,
        "title": "Multi-Source Schema Import & Gateway",
        "description": "Stage CSV/TSV/OpenAPI/JSON/DDL files as-is or pull schemas from SQL, REST, AWS S3 & Azure ADLS.",
        "target_url": "/dictionary#pane-import",
        "view_pane_id": "pane-import",
        "min_rbac_tier": 20,
        "route_implemented": True,
        "badge_label": "STEP 1",
    },
    {
        "module_code": "WB_STEWARD_REVIEW",
        "section_group": "4. INGESTION & STEWARD",
        "sort_order": 100,
        "title": "Steward Source -> Target Workbench",
        "description": "Review staged source columns side-by-side against target definitions and approve batches.",
        "target_url": "/dictionary/steward",
        "view_pane_id": "",
        "min_rbac_tier": 25,
        "route_implemented": True,
        "badge_label": "STEP 2",
    },
    {
        "module_code": "WB_CREATE_TABLE",
        "section_group": "5. MODEL & CONTRACT BUILDERS",
        "sort_order": 110,
        "title": "Create Composed Table",
        "description": "Assemble DataItems into a DRAFT domain table (tbl_*) with supporting specs for Approver finalization.",
        "target_url": "/dictionary#pane-create-table",
        "view_pane_id": "pane-create-table",
        "min_rbac_tier": 20,
        "route_implemented": True,
        "requires_documentation": True,
        "default_draft_status": "DRAFT",
        "badge_label": "DRAFT + DOC",
    },
    {
        "module_code": "WB_CREATE_API",
        "section_group": "5. MODEL & CONTRACT BUILDERS",
        "sort_order": 120,
        "title": "Create API Interface",
        "description": "Design a DRAFT REST/OpenAPI or GraphQL contract with supporting architecture docs before approval.",
        "target_url": "/dictionary#pane-create-api",
        "view_pane_id": "pane-create-api",
        "min_rbac_tier": 25,
        "route_implemented": True,
        "requires_documentation": True,
        "default_draft_status": "DRAFT",
        "badge_label": "DRAFT + DOC",
    },
    {
        "module_code": "WB_CREATE_SEMANTIC",
        "section_group": "5. MODEL & CONTRACT BUILDERS",
        "sort_order": 130,
        "title": "Create Semantic Model",
        "description": "Author a DRAFT star-schema & KPI semantic model with supporting BI docs for Approver sign-off.",
        "target_url": "/dictionary#pane-create-semantic",
        "view_pane_id": "pane-create-semantic",
        "min_rbac_tier": 25,
        "route_implemented": True,
        "requires_documentation": True,
        "default_draft_status": "DRAFT",
        "badge_label": "DRAFT + DOC",
    },
    {
        "module_code": "WB_ANALYST_DOCS",
        "section_group": "2. GOVERNANCE & SECURITY",
        "sort_order": 55,
        "title": "Supporting Docs & Draft Approval Queue",
        "description": "Analyst-ready repository of all supporting specs, justifications & DRAFT assets awaiting Approver sign-off.",
        "target_url": "/dictionary#pane-docs-queue",
        "view_pane_id": "pane-docs-queue",
        "min_rbac_tier": 10,
        "route_implemented": True,
        "requires_documentation": False,
        "default_draft_status": "APPROVED",
        "badge_label": "ANALYST",
    },
    {
        "module_code": "WB_ADMIN_FUNNEL",
        "section_group": "6. GOVERNANCE OPERATIONS",
        "sort_order": 140,
        "title": "Partner & Client Onboarding Console",
        "description": "Manage the 4-stage onboarding funnel, Step 3 Vault Seal, Step 4 Provisioning & Approval Docs.",
        "target_url": "/onboard/admin",
        "view_pane_id": "",
        "min_rbac_tier": 30,
        "route_implemented": True,
        "badge_label": "ADMIN",
    },
    {
        "module_code": "WB_PARTNER_TEAM_HUB",
        "section_group": "6. GOVERNANCE OPERATIONS",
        "sort_order": 150,
        "title": "Recursive Partner Team Hub",
        "description": "Inspect multi-tier Partner-Team upline/downline hierarchies and issue downline invitations.",
        "target_url": "/partners/team",
        "view_pane_id": "",
        "min_rbac_tier": 10,
        "route_implemented": True,
        "badge_label": "CHANNEL",
    },
    {
        "module_code": "WB_AZURE_DEPLOY_PREVIEW",
        "section_group": "6. GOVERNANCE OPERATIONS",
        "sort_order": 160,
        "title": "Azure Container Cutover Telemetry",
        "description": "Live Azure Container Apps & Squarespace DNS cutover readiness dashboard (scheduled next release).",
        "target_url": "/deploy/azure-cutover",
        "view_pane_id": "",
        "min_rbac_tier": 30,
        "route_implemented": False,
        "badge_label": "PLANNED",
    },
]

SEED_API_INTERFACES = [
    {
        "api_code": "api_partner_onboarding_v1",
        "name": "Governed Partner Onboarding & Attribution API",
        "protocol": "REST_OPENAPI_3",
        "http_method": "GET",
        "endpoint_path": "/api/v1/onboarding/workflows",
        "source_table_code": "tbl_entity_identity",
        "exposed_item_codes": ["entity.legal_name", "entity.dba_organization", "entity.primary_email", "entity.jurisdiction", "sales.territory_focus"],
        "auth_policy_id": "POL-SOL-001",
        "security_id": "SEC-PII-20",
        "enforce_dictionary_masking": True,
        "status": "APPROVED",
        "description": "Serves partner identity and attribution records with automatic dictionary RBAC masking.",
    }
]

SEED_SEMANTIC_MODELS = [
    {
        "model_code": "sem_partner_channel_attribution",
        "name": "Partner Channel & Multi-Tier Override Semantic Model",
        "domain": "CHANNEL_REVENUE",
        "grain_description": "One row per attributed enterprise deal or partner payout period",
        "fact_table_code": "tbl_tax_and_payout",
        "dimension_table_codes": ["tbl_entity_identity", "tbl_team_hierarchy"],
        "measure_definitions": [
            {"name": "Effective Commission Rate %", "expression": "AVG(payout.commission_rate_pct)", "data_item_code": "payout.commission_rate_pct", "format": "0.00%"}
        ],
        "attribute_item_codes": ["entity.legal_name", "entity.jurisdiction", "sales.territory_focus", "sales.parent_partner_code"],
        "policy_id": "POL-NUM-001",
        "security_id": "SEC-FIN-25",
        "status": "APPROVED",
        "description": "Canonical BI & AI semantic layer for executive partner revenue and override reporting.",
    }
]



SEED_PARTNER_OP_MODULES = [
    {
        "module_code": "POP_TEAM_HIERARCHY",
        "section_group": "1. TEAM & DELEGATION",
        "sort_order": 10,
        "title": "Team Management Functions",
        "description": "View your partner organization, share referral links & onboard new sub-teams or associates.",
        "view_pane_id": "pane-pop-team",
        "target_url": "/partners/team#pane-pop-team",
        "min_rbac_tier": 10,
        "required_capability": "",
        "route_implemented": True,
        "badge_label": "CORE",
    },
    {
        "module_code": "POP_DELEGATION",
        "section_group": "1. TEAM & DELEGATION",
        "sort_order": 20,
        "title": "Authority & Role Delegation",
        "description": "Delegate interview, recruiting, document sign-off, or deal evaluation rights to team leads.",
        "view_pane_id": "pane-pop-delegate",
        "target_url": "/partners/team#pane-pop-delegate",
        "min_rbac_tier": 20,
        "required_capability": "CAN_DELEGATE",
        "route_implemented": True,
        "badge_label": "RBAC",
    },
    {
        "module_code": "POP_INTERVIEW_ROOM",
        "section_group": "2. INTERVIEWS & DOCUMENTS",
        "sort_order": 30,
        "title": "Candidate Interview Room",
        "description": "Conduct structured interviews with self-learning dropdowns, rubric scoring & 1-click invite issuance.",
        "view_pane_id": "pane-pop-interview",
        "target_url": "/partners/team#pane-pop-interview",
        "min_rbac_tier": 10,
        "required_capability": "CAN_INTERVIEW",
        "route_implemented": True,
        "badge_label": "SMART UI",
    },
    {
        "module_code": "POP_SHARED_DOCS",
        "section_group": "2. INTERVIEWS & DOCUMENTS",
        "sort_order": 40,
        "title": "Document Exchange & Acceptance Vault",
        "description": "Share playbooks, NDAs & proposals with partners/candidates and track formal acceptance.",
        "view_pane_id": "pane-pop-docs",
        "target_url": "/partners/team#pane-pop-docs",
        "min_rbac_tier": 10,
        "required_capability": "CAN_SHARE_DOCS",
        "route_implemented": True,
        "badge_label": "VAULT",
    },
    {
        "module_code": "POP_ROI_DIAGNOSTIC",
        "section_group": "3. DEAL EVALUATION & ESCALATION",
        "sort_order": 45,
        "title": "ROI Leakage Diagnostic & Solution Matcher",
        "description": "Capture real client operational metrics, quantify annual ROI leakage & prescribe automated GovernanceFirst™ solutions.",
        "view_pane_id": "pane-pop-roi",
        "target_url": "/partners/team#pane-pop-roi",
        "min_rbac_tier": 10,
        "required_capability": "CAN_EVALUATE_DEALS",
        "route_implemented": True,
        "badge_label": "ROI ENGINE",
    },
    {
        "module_code": "POP_DEAL_EVAL",
        "section_group": "3. DEAL EVALUATION & ESCALATION",
        "sort_order": 50,
        "title": "Deal Registration & Evaluation Engine",
        "description": "Score enterprise deals across MEDDPICC + GovernanceFit + Margin and escalate for higher-up sign-off.",
        "view_pane_id": "pane-pop-deals",
        "target_url": "/partners/team#pane-pop-deals",
        "min_rbac_tier": 10,
        "required_capability": "CAN_EVALUATE_DEALS",
        "route_implemented": True,
        "badge_label": "MEDDPICC",
    },
    {
        "module_code": "POP_HIGHER_APPROVAL",
        "section_group": "3. DEAL EVALUATION & ESCALATION",
        "sort_order": 60,
        "title": "Executive Higher-Up Approval Queue",
        "description": "Accept or reject evaluated deals & governance requests requiring Principal / Executive sign-off.",
        "view_pane_id": "pane-pop-approvals",
        "target_url": "/partners/team#pane-pop-approvals",
        "min_rbac_tier": 25,
        "required_capability": "CAN_APPROVE_DEALS",
        "route_implemented": True,
        "badge_label": "EXEC GATE",
    },
    {
        "module_code": "POP_ADMIN_CONSOLE",
        "section_group": "4. CONTROL PLANE LINKS",
        "sort_order": 70,
        "title": "4-Stage Onboarding Admin Console",
        "description": "Jump to Step 0-4 Partner Funnel, Step 3 Vault Seal & Step 4 Resource Provisioning.",
        "view_pane_id": "",
        "target_url": "/onboard/admin",
        "min_rbac_tier": 30,
        "required_capability": "",
        "route_implemented": True,
        "badge_label": "ADMIN",
    },
    {
        "module_code": "POP_DATA_WORKBENCH",
        "section_group": "4. CONTROL PLANE LINKS",
        "sort_order": 80,
        "title": "Data Governance & Registry Workbench",
        "description": "Open the Global Data Dictionary (1 -> Many), Schema Gateway & Model Builders.",
        "view_pane_id": "",
        "target_url": "/dictionary",
        "min_rbac_tier": 10,
        "required_capability": "",
        "route_implemented": True,
        "badge_label": "REGISTRY",
    },
]






SEED_SITES = [
    {"site_id": "SITE_PRODUCTION", "site_type": "PRODUCTION", "url": "https://app.cleardatasolutionsinc.net", "site_name": "GovernanceFirst™ Production Control Plane", "sort_order": 10, "is_active": True},
    {"site_id": "SITE_STATIC_PUBLIC", "site_type": "STATIC", "url": "/ui", "site_name": "Clear Data Solutions Public Static Portal (Squarespace)", "sort_order": 20, "is_active": True},
    {"site_id": "SITE_TEST_SANDBOX", "site_type": "TEST", "url": "http://127.0.0.1:8000", "site_name": "GovernanceFirst™ Local & Staging Test Environment", "sort_order": 30, "is_active": True},
]

SEED_CATEGORIES = [
    {"category_id": "CAT_STATIC_MARKETPLACE", "site_id": "SITE_STATIC_PUBLIC", "category_name": "1. Paradigm & Dimensions", "desc": "Zero-PII 100% Client-Side / BYOC execution guarantee, $0 compute markup & 14-day deployment.", "target_url": "/ui#sec-paradigm", "sort_order": 1, "is_active": True},
    {"category_id": "CAT_STATIC_ROI", "site_id": "SITE_STATIC_PUBLIC", "category_name": "2. Guided Evaluation & ROI", "desc": "Self-guided role evaluation for CISO, CFO, VP Data & CEO with capability tags.", "target_url": "/ui#sec-evaluation", "sort_order": 2, "is_active": True},
    {"category_id": "CAT_PUBLIC_PORTAL", "site_id": "SITE_STATIC_PUBLIC", "category_name": "3. Partner Portal & Apply", "desc": "Public partner ecosystem application, self-interview CTA & token-gated onboarding.", "target_url": "/partners/apply", "sort_order": 3, "is_active": True},
    {"category_id": "CAT_PARTNER_OPS", "site_id": "SITE_PRODUCTION", "category_name": "Operational Desktop", "desc": "Team hierarchy, authority delegation, candidate interview room, document vault & deal lifecycle.", "target_url": "/partners/team#pane-pop-team", "sort_order": 10, "is_active": True},
    {"category_id": "CAT_DATA_WORKBENCH", "site_id": "SITE_PRODUCTION", "category_name": "Data Governance Workbench", "desc": "Canonical 1->Many Data Dictionary, Source->Target Steward Workbench & Model Builders.", "target_url": "/dictionary", "sort_order": 20, "is_active": True},
    {"category_id": "CAT_ADMIN_PLANE", "site_id": "SITE_PRODUCTION", "category_name": "Admin Control Plane", "desc": "4-Stage Onboarding Funnel, Reference Tables Management Plane & Operational Tables Plane.", "target_url": "/onboard/admin", "sort_order": 30, "is_active": True},
]

SEED_SUB_CATEGORIES = [
    {"sub_category_id": "SUB_STATIC_PARADIGM", "category_id": "CAT_STATIC_MARKETPLACE", "sub_category_name": "Zero-PII & BYOC Architecture", "target_url": "/ui#sec-paradigm", "desc": "100% Client-Side / BYOC execution, $0 compute markup & 14-day deployment velocity.", "plane_scope": "PUBLIC_STATIC", "sort_order": 1, "is_active": True},
    {"sub_category_id": "SUB_STATIC_EVAL", "category_id": "CAT_STATIC_ROI", "sub_category_name": "Role-Based Self-Evaluation", "target_url": "/ui#sec-evaluation", "desc": "Analyze GovernanceFirst by role (CISO, CFO, VP Data, CEO) & capability tags.", "plane_scope": "PUBLIC_STATIC", "sort_order": 2, "is_active": True},
    {"sub_category_id": "SUB_PUBLIC_STATIC", "category_id": "CAT_PUBLIC_PORTAL", "sub_category_name": "Public & Static Portal Forms", "target_url": "/partners/apply", "desc": "Public partner application CTA, self-interview CTA, and token-gated onboarding.", "plane_scope": "PUBLIC_STATIC", "sort_order": 5, "is_active": True},
    {"sub_category_id": "SUB_TEAM_DELEGATION", "category_id": "CAT_PARTNER_OPS", "sub_category_name": "1. Team & Authority Delegation", "target_url": "/partners/team#pane-pop-team", "desc": "Team management functions, recursive partner downline recruiting, and capability delegation.", "plane_scope": "PARTNER_PLANE", "sort_order": 10, "is_active": True},
    {"sub_category_id": "SUB_INTERVIEWS_DOCS", "category_id": "CAT_PARTNER_OPS", "sub_category_name": "2. Interviews & Document Vault", "target_url": "/partners/team#pane-pop-interview", "desc": "Candidate interview room with AI/Response ML scoring and bi-directional document acceptance vault.", "plane_scope": "PARTNER_PLANE", "sort_order": 20, "is_active": True},
    {"sub_category_id": "SUB_DEAL_LIFECYCLE", "category_id": "CAT_PARTNER_OPS", "sub_category_name": "3. Deals & Production Lifecycle", "target_url": "/partners/team#pane-pop-deals", "desc": "ROI leakage diagnostics, Draft-only deal co-evaluation, and Management deal status promotions.", "plane_scope": "PARTNER_PLANE", "sort_order": 30, "is_active": True},
    {"sub_category_id": "SUB_DATA_GOVERNANCE", "category_id": "CAT_DATA_WORKBENCH", "sub_category_name": "Data Dictionary & Steward Review", "target_url": "/dictionary", "desc": "Canonical 1->Many Data Dictionary, Source->Target Steward Workbench, Composed Tables, APIs & Semantic Models.", "plane_scope": "WORKBENCH_PLANE", "sort_order": 40, "is_active": True},
    {"sub_category_id": "SUB_ADMIN_CONTROL", "category_id": "CAT_ADMIN_PLANE", "sub_category_name": "Onboarding & Two-Plane Manager", "target_url": "/onboard/admin", "desc": "4-Stage Onboarding Funnel, Reference Tables Management Plane, and Operational Tables Management Plane.", "plane_scope": "ADMIN_PLANE", "sort_order": 50, "is_active": True},
]

SEED_FUNCTIONALITIES = [
    # Static / Public Screens (Strictly isolated to SITE_STATIC_PUBLIC)
    {"functionality_id": "FN_STATIC_UI_HOME", "sub_category_id": "SUB_STATIC_PARADIGM", "functionality_name": "GovernanceFirst™ Data Marketplace (/ui)", "screen_type": "STATIC_PAGE", "target_url": "/ui#sec-paradigm", "view_pane_id": "", "desc": "Public static landing page replacing Squarespace with Zero-PII & BYOC guarantees.", "is_public": True, "badge_label": "STATIC", "sort_order": 1},
    {"functionality_id": "FN_STATIC_ROLE_EVAL", "sub_category_id": "SUB_STATIC_EVAL", "functionality_name": "Self-Guided Role & Capability Explorer", "screen_type": "STATIC_PAGE", "target_url": "/ui#sec-evaluation", "view_pane_id": "", "desc": "Interactive CISO, CFO, VP Data & CEO evaluation and capability tag filter.", "is_public": True, "badge_label": "EXPLORE", "sort_order": 2},
    {"functionality_id": "FN_PUBLIC_PARTNER_APPLY", "sub_category_id": "SUB_PUBLIC_STATIC", "functionality_name": "Partner Ecosystem Application CTA Form", "screen_type": "STATIC_PAGE", "target_url": "/partners/apply", "view_pane_id": "", "desc": "Public landing page & inbound partner inquiry capture form.", "is_public": True, "badge_label": "PUBLIC", "sort_order": 10},
    {"functionality_id": "FN_PUBLIC_SELF_INTERVIEW", "sub_category_id": "SUB_PUBLIC_STATIC", "functionality_name": "Applicant Self-Interview CTA Screen", "screen_type": "STATIC_PAGE", "target_url": "/partners/self-interview", "view_pane_id": "", "desc": "Public self-guided candidate interview form with AI scoring.", "is_public": True, "badge_label": "PUBLIC", "sort_order": 20},
    {"functionality_id": "FN_PUBLIC_ONBOARD_PORTAL", "sub_category_id": "SUB_PUBLIC_STATIC", "functionality_name": "Partner & Client Self-Onboarding Portal", "screen_type": "STATIC_PAGE", "target_url": "/onboard", "view_pane_id": "", "desc": "Token-gated Step 2 NDA, W-9/W-8BEN, and payout submission portal.", "is_public": True, "badge_label": "PORTAL", "sort_order": 30},
    {"functionality_id": "FN_PUBLIC_BUYER_DEAL_ROOM", "sub_category_id": "SUB_PUBLIC_STATIC", "functionality_name": "Live Buyer Deal Room & ROI Calibrator", "screen_type": "SCREEN", "target_url": "/deals/room/demo", "view_pane_id": "", "desc": "Glass-wall buyer deal room with interactive economic value calculator and live production links.", "is_public": True, "badge_label": "DEAL ROOM", "sort_order": 40},

    # Partner Operational Plane Screens/Forms
    {"functionality_id": "FN_POP_TEAM", "sub_category_id": "SUB_TEAM_DELEGATION", "functionality_name": "Team Management Functions", "screen_type": "SCREEN", "target_url": "/partners/team#pane-pop-team", "view_pane_id": "pane-pop-team", "desc": "View partner organization tree, share referral links & recruit sub-teams.", "is_public": False, "badge_label": "CORE", "sort_order": 10},
    {"functionality_id": "FN_POP_DELEGATE", "sub_category_id": "SUB_TEAM_DELEGATION", "functionality_name": "Authority & Role Delegation Form", "screen_type": "FORM", "target_url": "/partners/team#pane-pop-delegate", "view_pane_id": "pane-pop-delegate", "desc": "Delegate interview, recruiting, document sign-off, or deal approval capabilities.", "is_public": False, "badge_label": "RBAC", "sort_order": 20},
    {"functionality_id": "FN_POP_APP_QUEUE", "sub_category_id": "SUB_INTERVIEWS_DOCS", "functionality_name": "Partner Application Management Queue", "screen_type": "SCREEN", "target_url": "/partners/applications", "view_pane_id": "", "desc": "Manage LinkedIn applicants (Shortlisted, Rejected, Interview Invitation Sent, Partner Onboarding In Progress) and launch CDS-FRM-001.", "is_public": False, "badge_label": "QUEUE", "sort_order": 25},
    {"functionality_id": "FN_POP_REG_FORM", "sub_category_id": "SUB_INTERVIEWS_DOCS", "functionality_name": "CDS Partner Registration Form (CDS-FRM-001)", "screen_type": "FORM", "target_url": "/partners/registration-form", "view_pane_id": "", "desc": "16-Section Excel-tabbed Partner Information and Registration Form prefilled from the Application Queue.", "is_public": False, "badge_label": "CDS-FRM-001", "sort_order": 28},
    {"functionality_id": "FN_POP_INTERVIEW", "sub_category_id": "SUB_INTERVIEWS_DOCS", "functionality_name": "Candidate Interview Room", "screen_type": "FORM", "target_url": "/partners/team#pane-pop-interview", "view_pane_id": "pane-pop-interview", "desc": "Conduct structured interviews with Response ML dropdowns & AI auto-scoring.", "is_public": False, "badge_label": "SMART UI", "sort_order": 30},
    {"functionality_id": "FN_POP_DOCS", "sub_category_id": "SUB_INTERVIEWS_DOCS", "functionality_name": "Document Exchange & Acceptance Vault", "screen_type": "SCREEN", "target_url": "/partners/team#pane-pop-docs", "view_pane_id": "pane-pop-docs", "desc": "Share playbooks, NDAs & proposals and track formal cryptographic acceptance.", "is_public": False, "badge_label": "VAULT", "sort_order": 40},
    {"functionality_id": "FN_POP_REV_SIM", "sub_category_id": "SUB_INTERVIEWS_DOCS", "functionality_name": "Partner Team & Exponential Revenue Hierarchy", "screen_type": "SCREEN", "target_url": "/partners/revenue-hierarchy", "view_pane_id": "pane-pop-rev-sim", "desc": "Interactive interview hierarchy showing Base Revenue + Cloud Revenue Share + Volume-Tier Base Escalation as team members/partners are added.", "is_public": True, "badge_label": "ROI TREE", "sort_order": 35},
    {"functionality_id": "FN_POP_ROI", "sub_category_id": "SUB_DEAL_LIFECYCLE", "functionality_name": "ROI Leakage Diagnostic & Solution Matcher", "screen_type": "FORM", "target_url": "/partners/team#pane-pop-roi", "view_pane_id": "pane-pop-roi", "desc": "Quantify client operational ROI leakage and prescribe automated GovernanceFirst™ suites.", "is_public": False, "badge_label": "ROI ENGINE", "sort_order": 45},
    {"functionality_id": "FN_POP_DEALS", "sub_category_id": "SUB_DEAL_LIFECYCLE", "functionality_name": "Deal Registration & Evaluation Engine", "screen_type": "FORM", "target_url": "/partners/team#pane-pop-deals", "view_pane_id": "pane-pop-deals", "desc": "Interactive Economic Value calculator & Draft-only deal co-evaluation screen.", "is_public": False, "badge_label": "MEDDPICC", "sort_order": 50},
    {"functionality_id": "FN_POP_APPROVALS", "sub_category_id": "SUB_DEAL_LIFECYCLE", "functionality_name": "Management Deal Status & Production Queue", "screen_type": "SCREEN", "target_url": "/partners/team#pane-pop-approvals", "view_pane_id": "pane-pop-approvals", "desc": "Management-only screen to promote deals to Approved, In Production, Cancel, or Return to Draft.", "is_public": False, "badge_label": "MGMT GATE", "sort_order": 60},

    # Data Governance Workbench Screens
    {"functionality_id": "FN_WB_DICTIONARY", "sub_category_id": "SUB_DATA_GOVERNANCE", "functionality_name": "Canonical Data Dictionary & Workbench", "screen_type": "SCREEN", "target_url": "/dictionary", "view_pane_id": "", "desc": "1->Many Canonical Data Dictionary, Source->Target Mapping Layer & Model Builders.", "is_public": False, "badge_label": "REGISTRY", "sort_order": 70},
    {"functionality_id": "FN_WB_STEWARD", "sub_category_id": "SUB_DATA_GOVERNANCE", "functionality_name": "Steward Source -> Target Review Workbench", "screen_type": "SCREEN", "target_url": "/dictionary/steward", "view_pane_id": "", "desc": "Approve staged schema batches, inspect exceptions & commit governed DataItems.", "is_public": False, "badge_label": "STEWARD", "sort_order": 75},

    # Admin Control Plane Screens
    {"functionality_id": "FN_ADMIN_CONSOLE", "sub_category_id": "SUB_ADMIN_CONTROL", "functionality_name": "Admin Control Plane & Two-Plane Manager", "screen_type": "SCREEN", "target_url": "/onboard/admin", "view_pane_id": "", "desc": "4-Stage Onboarding Funnel + Reference Tables Plane + Operational Management Plane.", "is_public": False, "badge_label": "ADMIN", "sort_order": 80},
]

SEED_USER_FUNCTIONALITIES = [
    # Principal Root Authority (Pierre Godard) gets FULL_ACCESS to every functionality
    {"id": "uf_root_all_1", "functionality_id": "FN_POP_TEAM", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_root_all_2", "functionality_id": "FN_POP_DELEGATE", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_root_app_queue", "functionality_id": "FN_POP_APP_QUEUE", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_base_app_queue", "functionality_id": "FN_POP_APP_QUEUE", "user_id": "*", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_root_reg_form", "functionality_id": "FN_POP_REG_FORM", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_base_reg_form", "functionality_id": "FN_POP_REG_FORM", "user_id": "*", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_root_all_3", "functionality_id": "FN_POP_INTERVIEW", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_root_all_4", "functionality_id": "FN_POP_DOCS", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_root_all_rev_sim", "functionality_id": "FN_POP_REV_SIM", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_base_rev_sim", "functionality_id": "FN_POP_REV_SIM", "user_id": "*", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_root_all_5", "functionality_id": "FN_POP_ROI", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_root_all_6", "functionality_id": "FN_POP_DEALS", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_root_all_7", "functionality_id": "FN_POP_APPROVALS", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "APPROVER", "status": "ACTIVE"},
    {"id": "uf_root_all_8", "functionality_id": "FN_WB_DICTIONARY", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_root_all_9", "functionality_id": "FN_WB_STEWARD", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "APPROVER", "status": "ACTIVE"},
    {"id": "uf_root_all_10", "functionality_id": "FN_ADMIN_CONSOLE", "user_id": "CDS-PRINCIPAL-ROOT", "access_level": "APPROVER", "status": "ACTIVE"},

    # Baseline '*' grants for any authenticated partner/operator (note: FN_POP_APPROVALS & FN_ADMIN_CONSOLE are NOT in '*' — granted explicitly per user!)
    {"id": "uf_base_1", "functionality_id": "FN_POP_TEAM", "user_id": "*", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_base_2", "functionality_id": "FN_POP_INTERVIEW", "user_id": "*", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_base_3", "functionality_id": "FN_POP_DOCS", "user_id": "*", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_base_4", "functionality_id": "FN_POP_ROI", "user_id": "*", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_base_5", "functionality_id": "FN_POP_DEALS", "user_id": "*", "access_level": "FULL_ACCESS", "status": "ACTIVE"},
    {"id": "uf_base_6", "functionality_id": "FN_WB_DICTIONARY", "user_id": "*", "access_level": "READ_ONLY", "status": "ACTIVE"},
]


SEED_CORPORATE_BENEFITS = [
    {"benefit_code": "ROI_REVENUE_GROWTH", "sort_order": 10, "label": "ROI & Direct Revenue Expansion", "description": "Expands recurring ARR, high-margin GovernanceFirst™ implementation billings, or partner override yield.", "is_active": True},
    {"benefit_code": "SALES_VELOCITY", "sort_order": 20, "label": "Sales Pipeline & Deal Velocity", "description": "Accelerates enterprise opportunity sourcing, protected deal registration, and pre-sales conversion.", "is_active": True},
    {"benefit_code": "MARKETING_REACH", "sort_order": 30, "label": "Marketing Reach & Channel Amplification", "description": "Scales brand authority, co-sell campaigns, and regional territory coverage across target verticals.", "is_active": True},
    {"benefit_code": "CUSTOMER_SUCCESS", "sort_order": 40, "label": "Customer Acquisition & Delivery Quality", "description": "Strengthens enterprise client modernization readiness, delivery capacity, and retention.", "is_active": True},
    {"benefit_code": "COMPLIANCE_IP_SHIELD", "sort_order": 50, "label": "Compliance, Legal & IP Protection", "description": "Enforces Mutual NDA, tax compliance, Glass Wall IP governance, and audit traceability.", "is_active": True},
]

SEED_PERSONA_TRACKS = [
    {"persona_code": "PARTNER_INDEPENDENT_TEAM", "sort_order": 10, "display_label": "Independent Partner — Team Building", "attribution_prefix": "TEAM", "default_bundle_code": "bundle_partner_independent_team", "default_benefit_code": "ROI_REVENUE_GROWTH", "can_recruit_downline": True, "is_active": True, "description": "Managing Partner practice lead authorized to recruit sub-teams and register enterprise deals."},
    {"persona_code": "PARTNER_ASSOCIATE", "sort_order": 20, "display_label": "Associate Partner (Referral / Outbound)", "attribution_prefix": "ASC", "default_bundle_code": "bundle_partner_associate", "default_benefit_code": "SALES_VELOCITY", "can_recruit_downline": False, "is_active": True, "description": "Referral and outbound partner rep routing qualified opportunities into CDS."},
    {"persona_code": "PARTNER_EMPLOYEE", "sort_order": 30, "display_label": "Partner as Employee (W-2 Internal AE)", "attribution_prefix": "EMP", "default_bundle_code": "bundle_partner_employee", "default_benefit_code": "SALES_VELOCITY", "can_recruit_downline": False, "is_active": True, "description": "Internal W-2 Account Executive or Delivery Lead with full corporate workspace parity."},
    {"persona_code": "CONTRACTOR", "sort_order": 40, "display_label": "Vetted Technical Contractor / Architect", "attribution_prefix": "CON", "default_bundle_code": "bundle_onboard_contractor", "default_benefit_code": "CUSTOMER_SUCCESS", "can_recruit_downline": False, "is_active": True, "description": "Vetted technical architect cleared for scoped delivery repositories and pre-sales seminars."},
    {"persona_code": "CLIENT", "sort_order": 50, "display_label": "Enterprise Client — GovernanceFirst™ Tenant", "attribution_prefix": "CLI", "default_bundle_code": "bundle_onboard_client", "default_benefit_code": "CUSTOMER_SUCCESS", "can_recruit_downline": False, "is_active": True, "description": "Enterprise customer tenant with dedicated metadata control plane and CMEK isolation."},
]

SEED_CAPABILITIES = [
    {"capability_code": "CAN_RECRUIT", "sort_order": 10, "display_label": "Recruit Downline Partner-Teams", "min_default_rbac_tier": 20, "is_delegatable": True, "is_active": True, "description": "Allows issuing Step 1 invitations and building multi-tier partner downlines."},
    {"capability_code": "CAN_DELEGATE", "sort_order": 20, "display_label": "Sub-Delegate Authority to Team Leads", "min_default_rbac_tier": 20, "is_delegatable": True, "is_active": True, "description": "Allows granting scoped operational capabilities to team leads."},
    {"capability_code": "CAN_INTERVIEW", "sort_order": 30, "display_label": "Conduct Candidate Interviews", "min_default_rbac_tier": 10, "is_delegatable": True, "is_active": True, "description": "Allows evaluating candidates in the Interview Room and triggering AI scoring."},
    {"capability_code": "CAN_SHARE_DOCS", "sort_order": 40, "display_label": "Share & Manage Partner Documents", "min_default_rbac_tier": 10, "is_delegatable": True, "is_active": True, "description": "Allows publishing collateral/NDAs to the Document Exchange Vault."},
    {"capability_code": "CAN_EVALUATE_DEALS", "sort_order": 50, "display_label": "Evaluate & Score Enterprise Deals", "min_default_rbac_tier": 10, "is_delegatable": True, "is_active": True, "description": "Allows running ROI diagnostics and submitting Draft deals to the Buyer Deal Room."},
    {"capability_code": "CAN_APPROVE_DEALS", "sort_order": 60, "display_label": "Management Deal Status & Approval Authority", "min_default_rbac_tier": 25, "is_delegatable": True, "is_active": True, "description": "Management authority to transition Deal Status (Approved, In Production, Cancel, Return to Draft)."},
]


SEED_DEAL_STATUSES = [
    {
        "status_code": "DRAFT",
        "display_label": "Draft",
        "sort_order": 10,
        "badge_style": "p-warn",
        "is_system_default": True,
        "allows_parameter_edits": True,
        "requires_management_authority": False,
        "reveals_production_telemetry": False,
        "is_active": True,
        "description": "System-assigned initial status. Commercial, scope, and buyer deal room parameters are editable while in Draft.",
    },
    {
        "status_code": "APPROVED",
        "display_label": "Approved",
        "sort_order": 20,
        "badge_style": "p-core",
        "is_system_default": False,
        "allows_parameter_edits": False,
        "requires_management_authority": True,
        "reveals_production_telemetry": False,
        "is_active": True,
        "description": "Signed off by Management (Principal Admin or Admin Delegate). Parameters are locked; must return to Draft to edit.",
    },
    {
        "status_code": "IN_PRODUCTION",
        "display_label": "In Production",
        "sort_order": 30,
        "badge_style": "p-ok",
        "is_system_default": False,
        "allows_parameter_edits": False,
        "requires_management_authority": True,
        "reveals_production_telemetry": True,
        "is_active": True,
        "description": "Live production deployment. Reveals real-time Supporting Reports, Executive Dashboard, Exceptions & Pending Enhancements URLs.",
    },
    {
        "status_code": "CANCEL",
        "display_label": "Cancel",
        "sort_order": 40,
        "badge_style": "p-bad",
        "is_system_default": False,
        "allows_parameter_edits": False,
        "requires_management_authority": True,
        "reveals_production_telemetry": False,
        "is_active": True,
        "description": "Deal cancelled or withdrawn. Parameters are locked unless returned to Draft by Management.",
    },
]


SEED_ECONOMIC_VALUE_BENCHMARKS = [
    {
        "category_code": "EV_GOV_HEADCOUNT",
        "sort_order": 10,
        "cost_category": "1. Data Governance Headcount",
        "mid_market_annual_usd": 495000,
        "large_enterprise_annual_usd": 1150000,
        "rationale": "Eliminates manual Data Governance VP/Director, Data Stewards & Compliance Prep FTEs via automated metadata capture.",
        "status": "APPROVED",
    },
    {
        "category_code": "EV_LEGACY_TOOLS",
        "sort_order": 20,
        "cost_category": "2. Legacy Tools & Audit Overhead",
        "mid_market_annual_usd": 220000,
        "large_enterprise_annual_usd": 780000,
        "rationale": "Replaces Collibra/Informatica/Alation licenses, 6-12 mo consulting rollouts, and manual external audit evidence prep.",
        "status": "APPROVED",
    },
    {
        "category_code": "EV_FINOPS_COMPUTE",
        "sort_order": 30,
        "cost_category": "3. Wasted Eng & Compute/AI FinOps",
        "mid_market_annual_usd": 380000,
        "large_enterprise_annual_usd": 1100000,
        "rationale": "Reclaims 35-45% wasted LLM/cloud compute and 35% data engineering schema/pipeline rework hours.",
        "status": "APPROVED",
    },
]


SEED_ROI_LEAKAGE_RULES = [
    {
        "rule_code": "LEAK_AI_FINOPS",
        "category_label": "Uncontrolled LLM / AI Token & Prompt Sprawl",
        "leakage_driver_desc": "Uncached frontier model calls, unrouted prompts, and shadow AI experiments leaking ~45% of monthly AI/Cloud inference spend.",
        "formula_factor": "AI_SPEND_WASTE",
        "multiplier_pct": 45,
        "recommended_solution_code": "CDS-AI-GATEWAY-PACK-V1",
        "recommended_solution_name": "GovernanceFirst™ Enterprise AI & RAG Accelerator",
        "target_subscription_annual_usd": 48000,
        "expected_capture_pct": 80,
        "deployment_days": 14,
        "status": "APPROVED",
    },
    {
        "rule_code": "LEAK_SCHEMA_REWORK",
        "category_label": "Manual Schema Mapping & Pipeline Rework Drag",
        "leakage_driver_desc": "Data engineers spending ~35% of capacity manually reconciling breaking source schemas, duplicate keys, and ad-hoc ETL scripts.",
        "formula_factor": "ENG_REWORK_HOURS",
        "multiplier_pct": 35,
        "recommended_solution_code": "CDS-DD-GLOBAL-CONTROL-PLANE",
        "recommended_solution_name": "GovernanceFirst™ Canonical Data Dictionary & Schema Gateway",
        "target_subscription_annual_usd": 60000,
        "expected_capture_pct": 75,
        "deployment_days": 14,
        "status": "APPROVED",
    },
    {
        "rule_code": "LEAK_COMPLIANCE_AUDIT",
        "category_label": "Manual PII Redaction & Audit Readiness Overhead",
        "leakage_driver_desc": "Manual compliance reviews, spreadsheet evidence gathering, and unmasked PII exposure across BI/AI consumers.",
        "formula_factor": "AUDIT_COMPLIANCE_DRAG",
        "multiplier_pct": 85,
        "recommended_solution_code": "CDS-PII-VAULT-AUDIT-PACK",
        "recommended_solution_name": "Zero-PII Deterministic Masking & SHA-256 Audit Ledger",
        "target_subscription_annual_usd": 42000,
        "expected_capture_pct": 85,
        "deployment_days": 10,
        "status": "APPROVED",
    },
    {
        "rule_code": "LEAK_LEGACY_SPRAWL",
        "category_label": "Legacy Database & Table Sprawl Maintenance Tax",
        "leakage_driver_desc": "Fragmented legacy SQL tables and unstandardized semantic KPIs inflating cloud compute and delayed executive reporting.",
        "formula_factor": "LEGACY_SPRAWL_TAX",
        "multiplier_pct": 30,
        "recommended_solution_code": "CDS-MODERNIZATION-TIER-PACK",
        "recommended_solution_name": "Automated Tier Modernization & Semantic KPI Layer",
        "target_subscription_annual_usd": 54000,
        "expected_capture_pct": 70,
        "deployment_days": 21,
        "status": "APPROVED",
    },
]



SEED_JOB_INTERVIEW_QUESTIONS = [
    {
        "question_code": "Q_ALL_GLASS_WALL",
        "job_track": "ALL_TRACKS",
        "sort_order": 10,
        "competency_dimension": "governance_alignment",
        "question_text": "How do you handle client data confidentiality, IP protection, and technical pre-sales boundaries when introducing an enterprise governance platform?",
        "expected_signal_keywords": ["nda", "confidential", "glass wall", "architect", "compliance", "pii", "audit", "governance", "security"],
        "status": "APPROVED",
    },
    {
        "question_code": "Q_TEAM_PRACTICE_SCALE",
        "job_track": "PARTNER_INDEPENDENT_TEAM",
        "sort_order": 20,
        "competency_dimension": "delivery_capacity",
        "question_text": "Describe your existing advisory practice or sales team capacity, and how many sub-partners or enterprise accounts you plan to onboard in the next 90 days.",
        "expected_signal_keywords": ["practice", "team", "reps", "accounts", "pipeline", "enterprise", "90 days", "quota", "territory", "managing"],
        "status": "APPROVED",
    },
    {
        "question_code": "Q_TEAM_EXEC_NETWORK",
        "job_track": "PARTNER_INDEPENDENT_TEAM",
        "sort_order": 30,
        "competency_dimension": "executive_network",
        "question_text": "Which C-suite or VP decision-makers (CIO, CDO, VP Data, CFO) do you currently advise on cloud modernization or AI readiness?",
        "expected_signal_keywords": ["cio", "cdo", "cto", "cfo", "vp", "director", "board", "executive", "healthcare", "fintech", "sponsor"],
        "status": "APPROVED",
    },
    {
        "question_code": "Q_ASSOC_OUTBOUND_ICP",
        "job_track": "PARTNER_ASSOCIATE",
        "sort_order": 20,
        "competency_dimension": "executive_network",
        "question_text": "Which target verticals and buyer personas do you reach best through warm introductions or outbound campaigns, and how do you qualify budget urgency?",
        "expected_signal_keywords": ["warm", "intro", "outbound", "vertical", "budget", "pain", "decision", "qualification", "pipeline", "discovery"],
        "status": "APPROVED",
    },
    {
        "question_code": "Q_TECH_DATA_GOVERNANCE",
        "job_track": "CONTRACTOR",
        "sort_order": 20,
        "competency_dimension": "domain_expertise",
        "question_text": "Walk through your hands-on experience designing canonical data dictionaries, schema migrations (SQL/Fabric/Snowflake/Databricks), and PII masking controls.",
        "expected_signal_keywords": ["sql", "fabric", "snowflake", "databricks", "schema", "dictionary", "lineage", "pii", "masking", "etl", "azure"],
        "status": "APPROVED",
    },
    {
        "question_code": "Q_EMP_QUOTA_EXECUTION",
        "job_track": "PARTNER_EMPLOYEE",
        "sort_order": 20,
        "competency_dimension": "delivery_capacity",
        "question_text": "Describe your enterprise B2B closing track record ($150k+ ACV deals) and how you run value-based ROI discovery with technical and financial buyers.",
        "expected_signal_keywords": ["acv", "closing", "enterprise", "roi", "meddpicc", "cfo", "proposal", "sow", "quota", "pipeline"],
        "status": "APPROVED",
    },
]

SEED_RESPONSE_ML_OPTIONS = [
    ("resp_Q_ALL_GLASS_WALL", "Strict adherence: always execute Mutual NDA first and escalate deep architecture scoping to CDS Principal Architects.", 5),
    ("resp_Q_ALL_GLASS_WALL", "Experienced with HIPAA/SOC2/GDPR client data boundaries and role-based PII masking.", 5),
    ("resp_Q_ALL_GLASS_WALL", "Standard commercial confidentiality; open to learning CDS Glass Wall escalation protocol.", 3),
    ("resp_Q_TEAM_PRACTICE_SCALE", "Established 5+ person advisory practice ready to onboard 3 sub-partners and 5 enterprise targets in 90 days.", 5),
    ("resp_Q_TEAM_PRACTICE_SCALE", "Independent principal with 2 senior outbound reps and active regional pipeline.", 4),
    ("resp_Q_TEAM_PRACTICE_SCALE", "Solo practitioner building initial team structure over the next quarter.", 3),
    ("resp_Q_TEAM_EXEC_NETWORK", "Direct active relationships with 10+ CIO/CDO/VP Data leaders in Healthcare & Financial Services.", 5),
    ("resp_Q_TEAM_EXEC_NETWORK", "Strong VP Engineering & IT Director network across mid-market and enterprise accounts.", 4),
    ("resp_Q_ASSOC_OUTBOUND_ICP", "Warm executive introductions into regulated Healthcare, FinTech, and Manufacturing accounts with active AI initiatives.", 5),
    ("resp_Q_ASSOC_OUTBOUND_ICP", "Targeted multi-channel outbound focused on legacy SQL/ERP modernization pain points.", 4),
    ("resp_Q_TECH_DATA_GOVERNANCE", "10+ yrs architecting Azure SQL, Microsoft Fabric, Purview, Snowflake & deterministic PII masking pipelines.", 5),
    ("resp_Q_TECH_DATA_GOVERNANCE", "Strong SQL/Python data engineering background with schema modeling and REST API integration experience.", 4),
    ("resp_Q_EMP_QUOTA_EXECUTION", "Consistent $1.5M+ annual enterprise quota attainment leading CFO-grade ROI & MEDDPICC deal cycles.", 5),
    ("resp_Q_EMP_QUOTA_EXECUTION", "Strong technical pre-sales and enterprise discovery background ready for full-cycle closing.", 4),
]


SEED_SELF_LEARNING_OPTIONS = [
    ("industry_vertical", "Healthcare & Life Sciences"),
    ("industry_vertical", "Financial Services & FinTech"),
    ("industry_vertical", "Manufacturing & Supply Chain ERP"),
    ("industry_vertical", "Public Sector & Defense"),
    ("industry_vertical", "Retail & Consumer Commerce"),
    ("cloud_stack", "Azure SQL / Microsoft Fabric / Purview"),
    ("cloud_stack", "Snowflake + dbt + AWS S3"),
    ("cloud_stack", "Databricks Unity Catalog + ADLS Gen2"),
    ("cloud_stack", "Legacy On-Prem SQL Server 2012-2019"),
    ("cloud_stack", "Salesforce CRM + ServiceNow"),
    ("deal_use_case", "Legacy ERP to Azure AI-Ready Data Modernization"),
    ("deal_use_case", "Enterprise Data Governance & PII Masking Control Plane"),
    ("deal_use_case", "Multi-Source Data Warehouse Consolidation"),
    ("deal_use_case", "Automated Compliance & Audit Lineage Deployment"),
]


PERSONA_ALIASES = {
    "AE_US": "PARTNER_EMPLOYEE",
    "SDR_AFFILIATE": "PARTNER_ASSOCIATE",
    "PARTNER": "PARTNER_INDEPENDENT_TEAM",
}



def _extract_unqualified_element_code(qualified_code: str) -> str:
    """Strips everything before the first dot so domain-qualified codes map cleanly to a single unqualified Data Element."""
    clean = (qualified_code or "").strip().lower()
    if "." in clean:
        return clean.split(".", 1)[1].strip() or clean
    return clean


def _default_ui_rendition_css(data_type: str, security_id: str, unqualified_code: str) -> Dict[str, Any]:
    """Determines approved UI Rendition CSS class and CSS style tokens based on type, security classification, and semantics."""
    dt = (data_type or "string").lower()
    sec = (security_id or "SEC-COM-10").upper()
    low = (unqualified_code or "").lower()

    if sec in ("SEC-FIN-25", "SEC-LEG-30") or any(k in low for k in ("tax_id", "ssn", "secret", "nda", "account_summary")):
        return {
            "ui_component_type": "masked_secret_badge",
            "ui_css_class": "cds-rendition-secret-mask",
            "ui_css_tokens": {
                "fontFamily": "Consolas, monospace",
                "color": "#fca5a5",
                "backgroundColor": "rgba(239,68,68,0.12)",
                "borderRadius": "6px",
                "padding": "2px 8px",
            },
        }
    if dt.startswith(("decimal", "money", "float", "int", "bigint")) and not low.endswith("_id"):
        return {
            "ui_component_type": "numeric_aligned",
            "ui_css_class": "cds-rendition-numeric-right",
            "ui_css_tokens": {
                "fontFamily": "Consolas, monospace",
                "color": "#6ee7b7",
                "textAlign": "right",
                "fontVariantNumeric": "tabular-nums",
            },
        }
    if low.endswith("_id") or "uuid" in dt or "code" in low or "token" in low or "handle" in low:
        return {
            "ui_component_type": "identifier_mono",
            "ui_css_class": "cds-rendition-key-mono",
            "ui_css_tokens": {
                "fontFamily": "Consolas, monospace",
                "color": "#7dd3fc",
                "fontWeight": "700",
            },
        }
    if "email" in dt or "email" in low or "phone" in low:
        return {
            "ui_component_type": "contact_link",
            "ui_css_class": "cds-rendition-contact",
            "ui_css_tokens": {
                "color": "#38bdf8",
                "textDecoration": "none",
            },
        }
    if "date" in dt or "time" in dt:
        return {
            "ui_component_type": "datetime_utc",
            "ui_css_class": "cds-rendition-datetime",
            "ui_css_tokens": {
                "fontFamily": "Consolas, monospace",
                "color": "#cbd5e1",
                "fontSize": "12px",
            },
        }
    return {
        "ui_component_type": "standard_text",
        "ui_css_class": "cds-rendition-text",
        "ui_css_tokens": {
            "color": "#f8fafc",
            "fontWeight": "500",
        },
    }


def _sync_fundamental_element_for_item(db: Session, item: DataItem) -> FundamentalDataElement:
    """
    Ensures the 1 -> Many Unqualified FundamentalDataElement exists in gf_fundamental_elements
    and binds item.fundamental_element_code + default UI rendition CSS if not already customized.
    """
    unqual = _extract_unqualified_element_code(item.code)
    item.fundamental_element_code = unqual
    css_defaults = _default_ui_rendition_css(item.data_type, item.security_id, unqual)

    if not item.ui_css_class or item.ui_css_class == "cds-field-standard":
        item.ui_css_class = css_defaults["ui_css_class"]
    if not item.ui_css_tokens:
        item.ui_css_tokens = css_defaults["ui_css_tokens"]

    fe = db.execute(select(FundamentalDataElement).where(FundamentalDataElement.element_code == unqual)).scalar_one_or_none()
    if not fe:
        fe = FundamentalDataElement(
            element_code=unqual,
            business_heading=item.label or _humanize_heading(unqual),
            canonical_data_type=item.data_type,
            policy_id=item.policy_id or "POL-NAM-001",
            security_id=item.security_id or "SEC-COM-10",
            ui_component_type=css_defaults["ui_component_type"],
            ui_css_class=css_defaults["ui_css_class"],
            ui_css_tokens=css_defaults["ui_css_tokens"],
            status=item.status or "APPROVED",
            description=f"Canonical unqualified Data Element (1 -> Many root for '*.{unqual}').",
        )
        db.add(fe)
        db.flush()
    else:
        # Promote status to APPROVED if any child mapping is APPROVED
        if (item.status or "").upper() == "APPROVED" and fe.status != "APPROVED":
            fe.status = "APPROVED"
    return fe




SEED_DYNAMIC_WF_DEFINITIONS = [
    {
        "workflow_code": "APPLICATION_WF",
        "display_name": "APPLICATION_WF — Standard Partner Application Screening (Phase 1)",
        "phase_role": "PHASE_1_APPLICATION",
        "next_workflow_code": "PARTNERONBOARDING_WF",
        "description": "Default Phase 1 dynamic checklist triggered on 'Join CDS Partner' CTA click or LinkedIn application submission; auto-launches PARTNERONBOARDING_WF upon completion.",
        "is_active": True,
    },
    {
        "workflow_code": "PARTNERONBOARDING_WF",
        "display_name": "PARTNERONBOARDING_WF — Standard Partner Onboarding & Vault Seal (Phase 2)",
        "phase_role": "PHASE_2_ONBOARDING",
        "next_workflow_code": "",
        "description": "Phase 2 dynamic onboarding workflow covering CDS-FRM-001, Mutual NDA, W-9/W-8BEN, Step 3 Vault Seal & Attribution ID activation.",
        "is_active": True,
    },
]


SEED_DYNAMIC_WF_TEMPLATES = [
    # Phase 1: APPLICATION_WF (Starts automatically when CTA 'Join CDS Partner' / 'Apply' is clicked or LinkedIn app is submitted)
    {
        "item_code": "APP_ITEM_1_INTAKE",
        "workflow_type": "APPLICATION_WF",
        "sort_order": 10,
        "title": "1. CTA / LinkedIn Application Intake & Profile Logged",
        "description": "Triggered automatically on 'Join CDS Partner' / 'Apply for Partner Program' CTA click or LinkedIn application submission.",
        "action_url_template": "/partners/applications?lead_id={lead_id}",
        "is_required": True,
        "is_active": True,
    },
    {
        "item_code": "APP_ITEM_2_SHORTLIST",
        "workflow_type": "APPLICATION_WF",
        "sort_order": 20,
        "title": "2. LinkedIn Title & Territory Screening (Shortlist)",
        "description": "Verify candidate LinkedIn job title, advisory background, and target territory alignment.",
        "action_url_template": "/partners/applications?lead_id={lead_id}",
        "is_required": True,
        "is_active": True,
    },
    {
        "item_code": "APP_ITEM_3_INTERVIEW_INVITE",
        "workflow_type": "APPLICATION_WF",
        "sort_order": 30,
        "title": "3. Interview Invitation Sent & Candidate Scheduled",
        "description": "Send discovery interview invitation or applicant self-interview CTA link.",
        "action_url_template": "/partners/self-interview/{lead_id}",
        "is_required": True,
        "is_active": True,
    },
    {
        "item_code": "APP_ITEM_4_INTERVIEW_PASS",
        "workflow_type": "APPLICATION_WF",
        "sort_order": 40,
        "title": "4. Discovery Interview Completed & Approved",
        "description": "Complete structured partner interview & AI rubric evaluation to clear APPLICATION_WF.",
        "action_url_template": "/partners/team?lead_id={lead_id}#pane-pop-interview",
        "is_required": True,
        "is_active": True,
    },

    # Phase 2: PARTNERONBOARDING_WF (Auto-starts when all required APPLICATION_WF items are completed)
    {
        "item_code": "ONB_ITEM_1_CDS_FRM_001",
        "workflow_type": "PARTNERONBOARDING_WF",
        "sort_order": 10,
        "title": "1. Complete CDS Partner Registration Form (CDS-FRM-001)",
        "description": "Review & sign all 16 sections of CDS-FRM-001 (prefilled automatically from APPLICATION_WF).",
        "action_url_template": "/partners/registration-form?lead_id={lead_id}",
        "is_required": True,
        "is_active": True,
    },
    {
        "item_code": "ONB_ITEM_2_NDA_AND_TAX",
        "workflow_type": "PARTNERONBOARDING_WF",
        "sort_order": 20,
        "title": "2. Countersigned Mutual NDA & W-9 / W-8BEN Upload",
        "description": "Submit executed Mutual NDA, IP Glass Wall acknowledgment, and tax/payout setup.",
        "action_url_template": "/onboard",
        "is_required": True,
        "is_active": True,
    },
    {
        "item_code": "ONB_ITEM_3_VAULT_SEAL",
        "workflow_type": "PARTNERONBOARDING_WF",
        "sort_order": 30,
        "title": "3. Compliance Review & Step 3 Cryptographic Vault Seal",
        "description": "Principal Admin verifies legal & tax artifacts and applies SHA-256 vault lock.",
        "action_url_template": "/onboard/admin",
        "is_required": True,
        "is_active": True,
    },
    {
        "item_code": "ONB_ITEM_4_PROVISION_ACTIVE",
        "workflow_type": "PARTNERONBOARDING_WF",
        "sort_order": 40,
        "title": "4. Attribution ID (CDS-...) & Workspace Activation",
        "description": "Provision RBAC tier, Partner Attribution ID, and active Partner Command access.",
        "action_url_template": "/partners/team",
        "is_required": True,
        "is_active": True,
    },
]


def init_and_seed() -> Dict[str, Any]:
    engine, SessionLocal = get_engine_and_session()
    Base.metadata.create_all(bind=engine)
    _ensure_schema_columns(engine)
    db: Session = SessionLocal()
    try:
        for pol in SEED_GOVERNANCE_POLICIES:
            existing_pol = db.execute(select(GovernancePolicy).where(GovernancePolicy.policy_id == pol["policy_id"])).scalar_one_or_none()
            if not existing_pol:
                db.add(GovernancePolicy(**pol))
            else:
                existing_pol.policy_scope = pol.get("policy_scope", "ELEMENT")
                existing_pol.category = pol["category"]
                existing_pol.name = pol["name"]
                existing_pol.rule_spec = pol["rule_spec"]

        for sec in SEED_SECURITY_CONTROLS:
            existing_sec = db.execute(select(SecurityControl).where(SecurityControl.security_id == sec["security_id"])).scalar_one_or_none()
            if not existing_sec:
                db.add(SecurityControl(**sec))
            else:
                existing_sec.classification_tier = sec["classification_tier"]
                existing_sec.min_rbac_tier = sec["min_rbac_tier"]
                existing_sec.encryption_standard = sec["encryption_standard"]
                existing_sec.masking_rule = sec["masking_rule"]
                existing_sec.masking_pattern = sec.get("masking_pattern", "NONE")
                existing_sec.audit_requirement = sec["audit_requirement"]
                existing_sec.description = sec["description"]

        for item in SEED_DATA_ITEMS:
            existing_item = db.execute(select(DataItem).where(DataItem.code == item["code"])).scalar_one_or_none()
            if not existing_item:
                db.add(DataItem(id=f"di_{uuid.uuid4().hex[:12]}", **item))
            else:
                existing_item.policy_id = item["policy_id"]
                existing_item.security_id = item["security_id"]
                existing_item.client_scope = item["client_scope"]
                if not existing_item.status:
                    existing_item.status = "APPROVED"
                existing_item.data_type = item["data_type"]
                if item.get("description"):
                    existing_item.description = item["description"]

        for tbl in SEED_COMPOSED_TABLES:
            existing_tbl = db.execute(select(ComposedTable).where(ComposedTable.code == tbl["code"])).scalar_one_or_none()
            if not existing_tbl:
                db.add(ComposedTable(id=f"ct_{uuid.uuid4().hex[:12]}", **tbl))
            else:
                existing_tbl.policy_id = tbl["policy_id"]
                existing_tbl.security_id = tbl["security_id"]
                existing_tbl.item_codes = tbl["item_codes"]
                if tbl.get("description"):
                    existing_tbl.description = tbl["description"]

        for pom in SEED_PARTNER_OP_MODULES:
            ex_pom = db.execute(select(PartnerOperationalModule).where(PartnerOperationalModule.module_code == pom["module_code"])).scalar_one_or_none()
            if not ex_pom:
                db.add(PartnerOperationalModule(**pom))
            else:
                ex_pom.section_group = pom["section_group"]
                ex_pom.sort_order = pom["sort_order"]
                ex_pom.title = pom["title"]
                ex_pom.description = pom["description"]
                ex_pom.view_pane_id = pom["view_pane_id"]
                ex_pom.target_url = pom["target_url"]
                ex_pom.min_rbac_tier = pom["min_rbac_tier"]
                ex_pom.required_capability = pom["required_capability"]
                ex_pom.route_implemented = pom["route_implemented"]
                ex_pom.badge_label = pom["badge_label"]

        for st_row in SEED_SITES:
            if not db.execute(select(SiteConfig).where(SiteConfig.site_id == st_row["site_id"])).scalar_one_or_none():
                db.add(SiteConfig(**st_row))

        for cat_row in SEED_CATEGORIES:
            if not db.execute(select(CategoryConfig).where(CategoryConfig.category_id == cat_row["category_id"])).scalar_one_or_none():
                db.add(CategoryConfig(**cat_row))

        for sub_row in SEED_SUB_CATEGORIES:
            if not db.execute(select(SubCategoryConfig).where(SubCategoryConfig.sub_category_id == sub_row["sub_category_id"])).scalar_one_or_none():
                db.add(SubCategoryConfig(**sub_row))

        sub_to_cat = {s.sub_category_id: s.category_id for s in db.execute(select(SubCategoryConfig)).scalars().all()}
        for fn in SEED_FUNCTIONALITIES:
            parent_cat_id = sub_to_cat.get(fn["sub_category_id"], "CAT_PARTNER_OPS")
            ex_fn = db.execute(select(FunctionalityItem).where(FunctionalityItem.functionality_id == fn["functionality_id"])).scalar_one_or_none()
            if not ex_fn:
                db.add(FunctionalityItem(category_id=parent_cat_id, **fn))
            else:
                ex_fn.sub_category_id = fn["sub_category_id"]
                if not (ex_fn.category_id or "").strip():
                    ex_fn.category_id = parent_cat_id

        for uf in SEED_USER_FUNCTIONALITIES:
            if not db.execute(select(UserFunctionalityGrant).where(UserFunctionalityGrant.id == uf["id"])).scalar_one_or_none():
                db.add(UserFunctionalityGrant(**uf))

        for cb in SEED_CORPORATE_BENEFITS:
            if not db.execute(select(CorporateBenefitConfig).where(CorporateBenefitConfig.benefit_code == cb["benefit_code"])).scalar_one_or_none():
                db.add(CorporateBenefitConfig(**cb))

        for pt in SEED_PERSONA_TRACKS:
            if not db.execute(select(PersonaTrackConfig).where(PersonaTrackConfig.persona_code == pt["persona_code"])).scalar_one_or_none():
                db.add(PersonaTrackConfig(**pt))

        for cap in SEED_CAPABILITIES:
            if not db.execute(select(CapabilityCatalogConfig).where(CapabilityCatalogConfig.capability_code == cap["capability_code"])).scalar_one_or_none():
                db.add(CapabilityCatalogConfig(**cap))

        for ds in SEED_DEAL_STATUSES:
            ex_ds = db.execute(select(DealStatusConfig).where(DealStatusConfig.status_code == ds["status_code"])).scalar_one_or_none()
            if not ex_ds:
                db.add(DealStatusConfig(**ds))
            else:
                if not ex_ds.display_label:
                    ex_ds.display_label = ds["display_label"]

        for evb in SEED_ECONOMIC_VALUE_BENCHMARKS:
            ex_ev = db.execute(select(EconomicValueBenchmark).where(EconomicValueBenchmark.category_code == evb["category_code"])).scalar_one_or_none()
            if not ex_ev:
                db.add(EconomicValueBenchmark(**evb))
            else:
                ex_ev.sort_order = evb["sort_order"]
                ex_ev.cost_category = evb["cost_category"]
                ex_ev.mid_market_annual_usd = evb["mid_market_annual_usd"]
                ex_ev.large_enterprise_annual_usd = evb["large_enterprise_annual_usd"]
                ex_ev.rationale = evb["rationale"]

        for r_rule in SEED_ROI_LEAKAGE_RULES:
            ex_r = db.execute(select(RoiLeakageRule).where(RoiLeakageRule.rule_code == r_rule["rule_code"])).scalar_one_or_none()
            if not ex_r:
                db.add(RoiLeakageRule(**r_rule))
            else:
                ex_r.category_label = r_rule["category_label"]
                ex_r.leakage_driver_desc = r_rule["leakage_driver_desc"]
                ex_r.multiplier_pct = r_rule["multiplier_pct"]
                ex_r.recommended_solution_code = r_rule["recommended_solution_code"]
                ex_r.recommended_solution_name = r_rule["recommended_solution_name"]
                ex_r.target_subscription_annual_usd = r_rule["target_subscription_annual_usd"]
                ex_r.expected_capture_pct = r_rule["expected_capture_pct"]
                ex_r.deployment_days = r_rule["deployment_days"]

        for jq in SEED_JOB_INTERVIEW_QUESTIONS:
            ex_jq = db.execute(select(JobInterviewQuestion).where(JobInterviewQuestion.question_code == jq["question_code"])).scalar_one_or_none()
            if not ex_jq:
                db.add(JobInterviewQuestion(**jq))
            else:
                ex_jq.job_track = jq["job_track"]
                ex_jq.sort_order = jq["sort_order"]
                ex_jq.competency_dimension = jq["competency_dimension"]
                ex_jq.question_text = jq["question_text"]
                ex_jq.expected_signal_keywords = jq["expected_signal_keywords"]

        for r_key, r_val, r_wt in SEED_RESPONSE_ML_OPTIONS:
            ex_ro = db.execute(select(SelfLearningOption).where(SelfLearningOption.field_key == r_key, SelfLearningOption.option_value == r_val)).scalar_one_or_none()
            if not ex_ro:
                db.add(SelfLearningOption(id=f"slo_{uuid.uuid4().hex[:10]}", field_key=r_key, option_value=r_val, usage_count=4, weight_score=r_wt))

        for f_key, opt_val in SEED_SELF_LEARNING_OPTIONS:
            ex_opt = db.execute(select(SelfLearningOption).where(SelfLearningOption.field_key == f_key, SelfLearningOption.option_value == opt_val)).scalar_one_or_none()
            if not ex_opt:
                db.add(SelfLearningOption(id=f"slo_{uuid.uuid4().hex[:10]}", field_key=f_key, option_value=opt_val, usage_count=5))

        for wm in SEED_WORKBENCH_MODULES:
            existing_wm = db.execute(select(WorkbenchModule).where(WorkbenchModule.module_code == wm["module_code"])).scalar_one_or_none()
            if not existing_wm:
                db.add(WorkbenchModule(**wm))
            else:
                existing_wm.section_group = wm["section_group"]
                existing_wm.sort_order = wm["sort_order"]
                existing_wm.title = wm["title"]
                existing_wm.description = wm["description"]
                existing_wm.target_url = wm["target_url"]
                existing_wm.view_pane_id = wm["view_pane_id"]
                existing_wm.min_rbac_tier = wm["min_rbac_tier"]
                existing_wm.route_implemented = wm["route_implemented"]
                existing_wm.requires_documentation = wm.get("requires_documentation", False)
                existing_wm.default_draft_status = wm.get("default_draft_status", "DRAFT")
                existing_wm.badge_label = wm["badge_label"]

        for api_def in SEED_API_INTERFACES:
            if not db.execute(select(ApiInterfaceSpec).where(ApiInterfaceSpec.api_code == api_def["api_code"])).scalar_one_or_none():
                db.add(ApiInterfaceSpec(**api_def))

        for sem_def in SEED_SEMANTIC_MODELS:
            if not db.execute(select(SemanticModelSpec).where(SemanticModelSpec.model_code == sem_def["model_code"])).scalar_one_or_none():
                db.add(SemanticModelSpec(**sem_def))

        for conn_cfg in SEED_SOURCE_CONNECTORS:
            existing_conn = db.execute(select(SourceConnectorConfig).where(SourceConnectorConfig.connector_code == conn_cfg["connector_code"])).scalar_one_or_none()
            if not existing_conn:
                db.add(SourceConnectorConfig(**conn_cfg))
            else:
                existing_conn.display_name = conn_cfg["display_name"]
                existing_conn.connector_category = conn_cfg["connector_category"]
                existing_conn.supported_formats = conn_cfg["supported_formats"]
                existing_conn.auth_mechanism = conn_cfg["auth_mechanism"]
                existing_conn.extraction_query_hint = conn_cfg["extraction_query_hint"]

        for bdl in SEED_SOLUTION_BUNDLES:
            existing = db.execute(select(SolutionBundle).where(SolutionBundle.code == bdl["code"])).scalar_one_or_none()
            if not existing:
                db.add(SolutionBundle(id=f"sb_{uuid.uuid4().hex[:12]}", **bdl))
            else:
                existing.granted_rbac_tier = bdl["granted_rbac_tier"]
                existing.security_id = bdl["security_id"]
                merged_ent = dict(existing.entitlements or {})
                merged_ent.update(bdl["entitlements"])
                existing.entitlements = merged_ent
                if not existing.policy_ids:
                    existing.policy_ids = bdl.get("policy_ids", [])
                # Only populate provisioning_blueprint if empty so live table edits are never overwritten
                if not existing.provisioning_blueprint:
                    existing.provisioning_blueprint = bdl["provisioning_blueprint"]
        for dwd in SEED_DYNAMIC_WF_DEFINITIONS:
            if not db.execute(select(DynamicWorkflowDefinition).where(DynamicWorkflowDefinition.workflow_code == dwd["workflow_code"])).scalar_one_or_none():
                db.add(DynamicWorkflowDefinition(**dwd))

        for dwt in SEED_DYNAMIC_WF_TEMPLATES:
            if not db.execute(select(DynamicWorkflowItemTemplate).where(DynamicWorkflowItemTemplate.item_code == dwt["item_code"])).scalar_one_or_none():
                db.add(DynamicWorkflowItemTemplate(**dwt))

        all_di = db.execute(select(DataItem)).scalars().all()
        for di_obj in all_di:
            _sync_fundamental_element_for_item(db, di_obj)
        db.commit()

        snapshot = {
            "event": "GLOBAL_DATA_DICTIONARY_100PCT_TABLE_DRIVEN",
            "dictionary_scope": "CDS-DD-GLOBAL",
            "backend": _ACTIVE_BACKEND,
            "principal_admin": PRINCIPAL_ADMIN_IDENTITY,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "counts": {
                "governance_policies": db.query(GovernancePolicy).count(),
                "security_controls": db.query(SecurityControl).count(),
                "data_items": db.query(DataItem).count(),
                "composed_tables": db.query(ComposedTable).count(),
                "solution_bundles": db.query(SolutionBundle).count(),
            },
        }
        snap_uri = upload_snapshot_blob("asset-snapshots", "registry_seed_latest.json", snapshot)
        snapshot["snapshot_uri"] = snap_uri
        return snapshot
    finally:
        db.close()



CORPORATE_BENEFIT_TAXONOMY: Dict[str, Dict[str, str]] = {
    "ROI_REVENUE_GROWTH": {
        "label": "ROI & Direct Revenue Expansion",
        "description": "Expands recurring ARR, high-margin GovernanceFirst™ implementation billings, or partner override yield.",
    },
    "SALES_VELOCITY": {
        "label": "Sales Pipeline & Deal Velocity",
        "description": "Accelerates enterprise opportunity sourcing, protected deal registration, and pre-sales conversion.",
    },
    "MARKETING_REACH": {
        "label": "Marketing Reach & Channel Amplification",
        "description": "Scales brand authority, co-sell campaigns, and regional territory coverage across target verticals.",
    },
    "CUSTOMER_SUCCESS": {
        "label": "Customer Acquisition & Delivery Quality",
        "description": "Strengthens enterprise client modernization readiness, delivery capacity, and retention.",
    },
    "COMPLIANCE_IP_SHIELD": {
        "label": "Compliance, Legal & IP Protection",
        "description": "Enforces Mutual NDA, tax compliance, Glass Wall IP governance, and audit traceability.",
    },
}


def _upsert_governance_request_document(
    db: Session,
    request_type: str,
    target_entity_id: str,
    target_entity_label: str,
    requested_by: str,
    corporate_benefit_category: str = "ROI_REVENUE_GROWTH",
    expected_kpi_impact: str = "",
    business_justification: str = "",
    decision_status: str = "PENDING_APPROVAL",
    decision_reason: str = "",
    decided_by: str = "",
    supporting_doc_name: str = "",
    supporting_doc_uri: str = "",
    supporting_doc_sha256: str = "",
) -> Dict[str, Any]:
    benefit_key = (corporate_benefit_category or "ROI_REVENUE_GROWTH").upper().strip()
    if benefit_key not in CORPORATE_BENEFIT_TAXONOMY:
        benefit_key = "ROI_REVENUE_GROWTH"

    # Reuse open PENDING_APPROVAL doc for same target_entity_id & request_type if updating decision, else create new
    doc = db.execute(
        select(GovernanceRequestDocument)
        .where(GovernanceRequestDocument.target_entity_id == target_entity_id)
        .where(GovernanceRequestDocument.request_type == request_type)
        .where(GovernanceRequestDocument.decision_status == "PENDING_APPROVAL")
    ).scalar_one_or_none()

    now_iso = datetime.now(timezone.utc).isoformat()
    if not doc:
        doc_id = f"GRD-{datetime.now(timezone.utc).strftime('%Y')}-{uuid.uuid4().hex[:6].upper()}"
        doc = GovernanceRequestDocument(
            doc_id=doc_id,
            request_type=request_type,
            target_entity_id=target_entity_id,
            target_entity_label=target_entity_label,
            requested_by=requested_by,
            business_justification=business_justification or f"Governance approval request for {target_entity_label}",
            corporate_benefit_category=benefit_key,
            expected_kpi_impact=expected_kpi_impact or CORPORATE_BENEFIT_TAXONOMY[benefit_key]["label"],
            supporting_doc_name=supporting_doc_name,
            supporting_doc_uri=supporting_doc_uri,
            supporting_doc_sha256=supporting_doc_sha256,
            decision_status=decision_status,
            decision_reason=decision_reason,
            decided_by=decided_by,
            decided_at_utc=now_iso if decision_status != "PENDING_APPROVAL" else "",
        )
        db.add(doc)
    else:
        if business_justification:
            doc.business_justification = business_justification
        if corporate_benefit_category:
            doc.corporate_benefit_category = benefit_key
        if expected_kpi_impact:
            doc.expected_kpi_impact = expected_kpi_impact
        if supporting_doc_name:
            doc.supporting_doc_name = supporting_doc_name
        if supporting_doc_uri:
            doc.supporting_doc_uri = supporting_doc_uri
        if supporting_doc_sha256:
            doc.supporting_doc_sha256 = supporting_doc_sha256
        doc.decision_status = decision_status
        doc.decision_reason = decision_reason
        if decision_status != "PENDING_APPROVAL":
            doc.decided_by = decided_by or PRINCIPAL_ADMIN_IDENTITY
            doc.decided_at_utc = now_iso

    payload_for_hash = {
        "doc_id": doc.doc_id,
        "request_type": doc.request_type,
        "target_entity_id": doc.target_entity_id,
        "target_entity_label": doc.target_entity_label,
        "requested_by": doc.requested_by,
        "corporate_benefit_category": doc.corporate_benefit_category,
        "corporate_benefit_label": CORPORATE_BENEFIT_TAXONOMY[doc.corporate_benefit_category]["label"],
        "expected_kpi_impact": doc.expected_kpi_impact,
        "business_justification": doc.business_justification,
        "supporting_doc_name": doc.supporting_doc_name,
        "supporting_doc_uri": doc.supporting_doc_uri,
        "supporting_doc_sha256": doc.supporting_doc_sha256,
        "decision_status": doc.decision_status,
        "decision_reason": doc.decision_reason,
        "decided_by": doc.decided_by,
        "decided_at_utc": doc.decided_at_utc,
    }
    doc.document_sha256 = hashlib.sha256(json.dumps(payload_for_hash, sort_keys=True).encode("utf-8")).hexdigest()
    payload_for_hash["document_sha256"] = doc.document_sha256

    doc.document_uri = upload_snapshot_blob(
        "legal-documents",
        f"governance-requests/{doc.doc_id}_{doc.decision_status.lower()}.json",
        payload_for_hash,
    )
    return payload_for_hash



def mask_single_value(value: Any, pattern: str) -> Any:
    """Applies a deterministic Global Data Dictionary masking pattern to a single field value."""
    if value is None or value == "":
        return value
    pat = (pattern or "NONE").upper().strip()
    if pat in ("NONE", "INHERIT_SECURITY_ID"):
        return value
    s = str(value)
    if pat == "ROLE_SCOPED":
        return "[RESTRICTED: TIER 10+]"
    if pat == "PARTIAL_CONTACT":
        if "@" in s:
            local, _, domain = s.partition("@")
            masked_local = (local[0] + "***") if local else "***"
            return f"{masked_local}@{domain}"
        digits = [c for c in s if c.isdigit()]
        if len(digits) >= 4:
            return f"***-***-{''.join(digits[-4:])}"
        return (s[:2] + "***") if len(s) > 2 else "***"
    if pat == "LAST_4_ONLY":
        clean = s.strip()
        tail = clean[-4:] if len(clean) >= 4 else clean
        return f"••••{tail}"
    if pat == "FULL_REDACT_HASH":
        digest = hashlib.sha256(s.encode("utf-8")).hexdigest()[:12]
        return f"[LOCKED • SHA256:{digest}...]"
    return value


def apply_dictionary_masking(
    field_map: Dict[str, Any],
    caller_rbac_tier: int = 30,
) -> Dict[str, Any]:
    """
    Evaluates a dictionary of {data_item_code: raw_value} against the Global Data Dictionary's
    DataItem -> SecurityControl rules and masks any field where caller_rbac_tier < min_rbac_tier.
    """
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        items = {i.code: i for i in db.execute(select(DataItem)).scalars().all()}
        sec_map = {s.security_id: s for s in db.execute(select(SecurityControl)).scalars().all()}
        masked_out: Dict[str, Any] = {}
        for code, val in field_map.items():
            di = items.get(code)
            if not di:
                masked_out[code] = val
                continue
            sec = sec_map.get(di.security_id or "SEC-COM-10")
            min_tier = sec.min_rbac_tier if sec else 10
            if caller_rbac_tier >= min_tier:
                masked_out[code] = val
            else:
                override = (di.masking_override or "INHERIT_SECURITY_ID").upper().strip()
                effective_pattern = (sec.masking_pattern if sec else "NONE") if override == "INHERIT_SECURITY_ID" else override
                masked_out[code] = mask_single_value(val, effective_pattern)
        return masked_out
    finally:
        db.close()


def _resolve_bundle(db: Session, persona_type: str, require_approved: bool = False) -> SolutionBundle:
    normalized = PERSONA_ALIASES.get(persona_type.upper().strip(), persona_type.upper().strip())
    bundle = db.execute(select(SolutionBundle).where(SolutionBundle.persona_type == normalized)).scalar_one_or_none()
    if not bundle:
        raise ValueError(f"Unsupported partner/persona track '{persona_type}'.")
    if require_approved and (bundle.status or "APPROVED").upper() != "APPROVED":
        raise ValueError(f"SolutionBundle '{bundle.code}' is currently '{bundle.status}' and cannot be assigned until APPROVED.")
    return bundle


def _dispatch_partner_autoresponder(lead: PartnerLeadInquiry) -> Dict[str, Any]:
    msg_id = f"auto_{uuid.uuid4().hex[:12]}"
    booking_url = os.getenv("CDS_PARTNER_DISCOVERY_BOOKING_URL", "https://cleardatasolutionsinc.net/partner-discovery")
    sender_email = os.getenv("CDS_AUTORESPONDER_FROM", PRINCIPAL_ADMIN_IDENTITY)
    campaign_tag = f" / {lead.utm_campaign}" if lead.utm_campaign else ""

    subject = f"Clear Data Solutions — Partner Ecosystem Inquiry Received [{lead.id}]"
    lines = [
        f"Hello {lead.full_name},",
        "",
        "Thank you for expressing interest in partnering with Clear Data Solutions (GovernanceFirst™ Control Plane).",
        "",
        f"We have logged your Partner Ecosystem inquiry (Reference ID: {lead.id}) sourced via {lead.ad_channel}{campaign_tag}.",
        "",
        "PROMOTIONAL ONBOARDING OFFER: Your Partner Subscription Fee is 100% WAIVED at this time under our Founding Partner Launch Promo (Promo Code: PROMO-FEE-WAIVED-2026 — $0.00 due at onboarding).",
        "",
        "How Our 4-Stage Governed Partner Onboarding Works:",
        f"  1. Discovery & Classification Alignment: Meet with Pierre Godard ({PRINCIPAL_ADMIN_IDENTITY}) to align on your territory, practice model, and commission structure.",
        "  2. Secure Document Vault Submission: Receive your locked post-interview onboarding link to upload your W-9 / W-8BEN, payout settlement profile, and countersigned Mutual NDA.",
        "  3. Compliance Verification & Vault Seal: Our governance team verifies completeness and seals your executed agreements.",
        "  4. Workspace & Attribution Activation: Receive your Partner Attribution ID (CDS-...) and GovernanceFirst™ workspace entitlements.",
        "",
        "Next Step — Schedule Your 20-Minute Partner Discovery Briefing:",
        booking_url,
        "",
        "Best regards,",
        "Pierre Godard",
        "Principal & Founder — Clear Data Solutions Inc.",
        PRINCIPAL_ADMIN_IDENTITY,
    ]
    plain_body = "\n".join(lines)

    delivery_mode = "VAULTED_DISPATCH_READY"
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    if smtp_host:
        try:
            smtp_port = int(os.getenv("SMTP_PORT", "587"))
            smtp_user = os.getenv("SMTP_USER", "").strip()
            smtp_pass = os.getenv("SMTP_PASS", "").strip()
            em = EmailMessage()
            em["Subject"] = subject
            em["From"] = sender_email
            em["To"] = lead.email
            em["Bcc"] = PRINCIPAL_ADMIN_IDENTITY
            em.set_content(plain_body)
            with smtplib.SMTP(smtp_host, smtp_port, timeout=8) as server:
                server.starttls()
                if smtp_user and smtp_pass:
                    server.login(smtp_user, smtp_pass)
                server.send_message(em)
            delivery_mode = "SENT_VIA_SMTP"
        except Exception as exc:
            delivery_mode = f"VAULTED_SMTP_DEFERRED ({type(exc).__name__})"

    dispatch_packet = {
        "message_id": msg_id,
        "lead_id": lead.id,
        "delivery_mode": delivery_mode,
        "from": sender_email,
        "to": lead.email,
        "bcc": PRINCIPAL_ADMIN_IDENTITY,
        "subject": subject,
        "ad_sourcing": {
            "ad_channel": lead.ad_channel,
            "campaign_id": lead.campaign_id,
            "ad_set_or_creative": lead.ad_set_or_creative,
            "utm_source": lead.utm_source,
            "utm_medium": lead.utm_medium,
            "utm_campaign": lead.utm_campaign,
            "referrer_partner_code": lead.referrer_partner_code,
        },
        "body": plain_body,
        "dispatched_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    snap_uri = upload_snapshot_blob("asset-snapshots", f"autoresponders/{lead.id}_{msg_id}.json", dispatch_packet)
    return {"message_id": msg_id, "delivery_mode": delivery_mode, "snapshot_uri": snap_uri}



def _build_wf_items_from_templates(db: Session, workflow_type: str, lead_id: str, auto_complete_first: bool = False) -> List[Dict[str, Any]]:
    tpls = db.execute(
        select(DynamicWorkflowItemTemplate)
        .where(DynamicWorkflowItemTemplate.workflow_type == workflow_type, DynamicWorkflowItemTemplate.is_active == True)
        .order_by(DynamicWorkflowItemTemplate.sort_order.asc())
    ).scalars().all()
    now_iso = datetime.now(timezone.utc).isoformat()
    out: List[Dict[str, Any]] = []
    for idx, t in enumerate(tpls):
        is_done = bool(auto_complete_first and idx == 0)
        url_rendered = (t.action_url_template or "").replace("{lead_id}", lead_id)
        out.append({
            "item_code": t.item_code,
            "workflow_type": t.workflow_type,
            "sort_order": t.sort_order,
            "title": t.title,
            "description": t.description,
            "action_url": url_rendered,
            "is_required": bool(t.is_required),
            "status": "COMPLETED" if is_done else "PENDING",
            "completed_by": "SYSTEM_CTA_TRIGGER" if is_done else "",
            "completed_at_utc": now_iso if is_done else "",
            "notes": "Auto-completed upon CTA / LinkedIn intake submission." if is_done else "",
        })
    return out


def start_or_get_application_wf(
    db: Session,
    lead: PartnerLeadInquiry,
    trigger_source: str = "CTA_JOIN_CDS_PARTNER",
    initial_workflow_code: str = "APPLICATION_WF",
) -> DynamicWorkflowInstance:
    """Starts the selected named Phase 1 workflow (default APPLICATION_WF) when CTA is clicked or LinkedIn app is submitted."""
    inst = db.execute(select(DynamicWorkflowInstance).where(DynamicWorkflowInstance.lead_id == lead.id)).scalar_one_or_none()
    if inst:
        return inst

    wf_code = (initial_workflow_code or "APPLICATION_WF").strip().upper()
    app_items = _build_wf_items_from_templates(db, wf_code, lead.id, auto_complete_first=True)
    wf_id = f"DWF-{datetime.now(timezone.utc).strftime('%Y')}-{uuid.uuid4().hex[:6].upper()}"
    inst = DynamicWorkflowInstance(
        wf_instance_id=wf_id,
        lead_id=lead.id,
        applicant_name=lead.full_name,
        business_name=lead.organization_name or "",
        email=lead.email,
        linkedin_job_title=lead.linkedin_job_title or lead.territory_focus or "",
        trigger_source=trigger_source,
        active_workflow_type=wf_code,
        application_wf_status="IN_PROGRESS",
        onboarding_wf_status="NOT_STARTED",
        items_state=app_items,
    )
    db.add(inst)
    db.add(AuditLedger(
        id=f"aud_{uuid.uuid4().hex[:12]}",
        workflow_id=wf_id,
        actor=lead.email,
        action="APPLICATION_WF_STARTED",
        details={"lead_id": lead.id, "trigger_source": trigger_source, "item_count": len(app_items)},
    ))
    return inst


def evaluate_and_advance_dynamic_workflow(db: Session, inst: DynamicWorkflowInstance, actor: str = PRINCIPAL_ADMIN_IDENTITY) -> Dict[str, Any]:
    """
    Checks if all required items in APPLICATION_WF are COMPLETED.
    If so, automatically closes APPLICATION_WF and starts PARTNERONBOARDING_WF (appending its configurable items).
    """
    items = list(inst.items_state or [])
    active_code = (inst.active_workflow_type or "APPLICATION_WF").strip().upper()
    wf_def = db.execute(select(DynamicWorkflowDefinition).where(DynamicWorkflowDefinition.workflow_code == active_code)).scalar_one_or_none()
    is_phase_1 = (wf_def.phase_role == "PHASE_1_APPLICATION") if wf_def else (active_code == "APPLICATION_WF")
    next_onb_code = (wf_def.next_workflow_code or "PARTNERONBOARDING_WF").strip().upper() if wf_def else "PARTNERONBOARDING_WF"

    phase1_codes = {
        d.workflow_code for d in db.execute(
            select(DynamicWorkflowDefinition).where(DynamicWorkflowDefinition.phase_role == "PHASE_1_APPLICATION")
        ).scalars().all()
    } | {"APPLICATION_WF"}

    app_items = [i for i in items if i.get("workflow_type") in phase1_codes]
    req_app_items = [i for i in app_items if i.get("is_required", True)]
    all_app_done = bool(req_app_items) and all(i.get("status") == "COMPLETED" for i in req_app_items)

    transitioned = False
    if all_app_done and is_phase_1 and inst.application_wf_status != "COMPLETED_HANDED_OFF":
        inst.application_wf_status = "COMPLETED_HANDED_OFF"
        inst.active_workflow_type = next_onb_code
        inst.onboarding_wf_status = "IN_PROGRESS"
        onb_items = _build_wf_items_from_templates(db, next_onb_code, inst.lead_id, auto_complete_first=False)
        existing_codes = {i.get("item_code") for i in items}
        for oi in onb_items:
            if oi["item_code"] not in existing_codes:
                items.append(oi)
        inst.items_state = items
        transitioned = True

        # Sync lead status to PARTNER_ONBOARDING_IN_PROGRESS
        lead = db.execute(select(PartnerLeadInquiry).where(PartnerLeadInquiry.id == inst.lead_id)).scalar_one_or_none()
        if lead:
            lead.status = "PARTNER_ONBOARDING_IN_PROGRESS"

        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=inst.wf_instance_id,
            actor=actor,
            action="APPLICATION_WF_COMPLETED_AUTO_STARTED_PARTNERONBOARDING_WF",
            details={"lead_id": inst.lead_id, "onboarding_items_seeded": len(onb_items)},
        ))

    # Also check if all required Phase 2 onboarding items are completed
    if inst.onboarding_wf_status == "IN_PROGRESS":
        onb_req = [i for i in items if i.get("workflow_type") not in phase1_codes and i.get("is_required", True)]
        if onb_req and all(i.get("status") == "COMPLETED" for i in onb_req):
            inst.onboarding_wf_status = "COMPLETED"
            inst.active_workflow_type = "COMPLETED"

    inst.updated_at = datetime.now(timezone.utc)
    return {
        "wf_instance_id": inst.wf_instance_id,
        "lead_id": inst.lead_id,
        "applicant_name": inst.applicant_name,
        "business_name": inst.business_name,
        "email": inst.email,
        "linkedin_job_title": inst.linkedin_job_title,
        "trigger_source": inst.trigger_source,
        "active_workflow_type": inst.active_workflow_type,
        "application_wf_status": inst.application_wf_status,
        "onboarding_wf_status": inst.onboarding_wf_status,
        "transitioned_to_onboarding": transitioned,
        "items": inst.items_state or [],
    }


def ingest_partner_lead_inquiry(
    full_name: str,
    email: str,
    phone: str = "",
    organization_name: str = "",
    linkedin_or_website: str = "",
    jurisdiction: str = "US-FL",
    territory_focus: str = "",
    interest_summary: str = "",
    ad_channel: str = "DIRECT_WEB",
    campaign_id: str = "",
    ad_set_or_creative: str = "",
    utm_source: str = "",
    utm_medium: str = "",
    utm_campaign: str = "",
    referrer_partner_code: str = "",
    raw_metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        lead_id = f"lead_{uuid.uuid4().hex[:12]}"
        lead = PartnerLeadInquiry(
            id=lead_id,
            full_name=full_name.strip(),
            email=email.strip(),
            phone=phone.strip(),
            organization_name=organization_name.strip(),
            linkedin_or_website=linkedin_or_website.strip(),
            jurisdiction=jurisdiction.strip() or "US-FL",
            territory_focus=territory_focus.strip(),
            interest_summary=interest_summary.strip(),
            ad_channel=(ad_channel or utm_source or "DIRECT_WEB").upper().strip(),
            campaign_id=campaign_id.strip(),
            ad_set_or_creative=ad_set_or_creative.strip(),
            utm_source=utm_source.strip(),
            utm_medium=utm_medium.strip(),
            utm_campaign=utm_campaign.strip(),
            referrer_partner_code=referrer_partner_code.strip(),
            raw_metadata=raw_metadata or {},
            status="STAGE_0_INBOUND_NEW",
        )
        db.add(lead)
        db.flush()
        dwf_inst = start_or_get_application_wf(db, lead, trigger_source=f"CTA_OR_LINKEDIN ({lead.ad_channel})")
        db.commit()

        ar = _dispatch_partner_autoresponder(lead)
        lead.autoresponder_status = ar["delivery_mode"]
        lead.autoresponder_message_id = ar["message_id"]
        lead.autoresponder_snapshot_uri = ar["snapshot_uri"]
        db.commit()

        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=lead_id,
            actor=f"AD_FEED_INGEST ({lead.ad_channel})",
            action="STAGE_0_PARTNER_CTA_CAPTURED_AND_AUTORESPONDER_TRIGGERED",
            details={
                "email": lead.email,
                "ad_channel": lead.ad_channel,
                "utm_campaign": lead.utm_campaign,
                "autoresponder_status": ar["delivery_mode"],
            },
            snapshot_uri=ar["snapshot_uri"],
        ))
        db.commit()

        return {
            "lead_id": lead.id,
            "wf_instance_id": dwf_inst.wf_instance_id,
            "active_workflow_type": dwf_inst.active_workflow_type,
            "status": lead.status,
            "full_name": lead.full_name,
            "email": lead.email,
            "ad_channel": lead.ad_channel,
            "utm_campaign": lead.utm_campaign,
            "autoresponder": ar,
        }
    finally:
        db.close()


def promote_lead_to_stage1_invitation(
    lead_id: str,
    persona_type: str,
    jurisdiction: Optional[str] = None,
    territory_focus: Optional[str] = None,
    parent_partner_code: Optional[str] = None,
    interview_notes: str = "",
    issued_by: str = PRINCIPAL_ADMIN_IDENTITY,
) -> Dict[str, Any]:
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        lead = db.execute(select(PartnerLeadInquiry).where(PartnerLeadInquiry.id == lead_id.strip())).scalar_one_or_none()
        if not lead:
            raise ValueError(f"Inbound lead '{lead_id}' not found.")

        inv_res = create_partner_invitation(
            persona_type=persona_type,
            candidate_name=lead.full_name,
            candidate_email=lead.email,
            organization_name=lead.organization_name,
            jurisdiction=jurisdiction or lead.jurisdiction or "US-FL",
            territory_focus=territory_focus or lead.territory_focus,
            parent_partner_code=parent_partner_code or lead.referrer_partner_code,
            interview_notes=interview_notes or f"Promoted from Ad Lead {lead.id} ({lead.ad_channel} / {lead.utm_campaign})",
            issued_by=issued_by,
        )

        lead.status = "PROMOTED_TO_STAGE_1"
        lead.assigned_invite_token = inv_res["token"]
        db.commit()

        return {
            "lead_id": lead.id,
            "lead_status": lead.status,
            "ad_channel": lead.ad_channel,
            "utm_campaign": lead.utm_campaign,
            **inv_res,
        }
    finally:
        db.close()


def create_partner_invitation(
    persona_type: str,
    candidate_name: str,
    candidate_email: str,
    organization_name: str = "",
    jurisdiction: str = "US-FL",
    territory_focus: str = "",
    parent_partner_code: str = "",
    interview_notes: str = "",
    issued_by: str = PRINCIPAL_ADMIN_IDENTITY,
) -> Dict[str, Any]:
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        bundle = _resolve_bundle(db, persona_type, require_approved=True)
        token = f"inv_{uuid.uuid4().hex[:14]}"
        inv = PartnerInvitation(
            token=token,
            persona_type=bundle.persona_type,
            candidate_name=candidate_name.strip(),
            organization_name=organization_name.strip(),
            candidate_email=candidate_email.strip(),
            jurisdiction=jurisdiction.strip() or "US-FL",
            territory_focus=territory_focus.strip(),
            parent_partner_code=parent_partner_code.strip(),
            interview_notes=interview_notes.strip(),
            issued_by=issued_by,
            status="STAGE_1_ASSIGNED",
        )
        db.add(inv)
        db.commit()

        snap_uri = upload_snapshot_blob(
            "asset-snapshots",
            f"invitations/{token}_stage1.json",
            {
                "stage": "STAGE_1_INTERVIEWER_ASSIGNED",
                "token": token,
                "assigned_class": bundle.persona_type,
                "bundle_name": bundle.name,
                "candidate_name": inv.candidate_name,
                "candidate_email": inv.candidate_email,
                "jurisdiction": inv.jurisdiction,
                "issued_by": issued_by,
            },
        )
        return {
            "token": token,
            "invite_url": f"/onboard?invite={token}",
            "persona_type": bundle.persona_type,
            "bundle_name": bundle.name,
            "granted_rbac_tier": bundle.granted_rbac_tier,
            "required_agreements": bundle.required_agreements,
            "candidate_name": inv.candidate_name,
            "organization_name": inv.organization_name,
            "candidate_email": inv.candidate_email,
            "jurisdiction": inv.jurisdiction,
            "territory_focus": inv.territory_focus,
            "parent_partner_code": inv.parent_partner_code,
            "status": inv.status,
            "snapshot_uri": snap_uri,
        }
    finally:
        db.close()


def get_partner_invitation(token: str) -> Dict[str, Any]:
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        inv = db.execute(select(PartnerInvitation).where(PartnerInvitation.token == token.strip())).scalar_one_or_none()
        if not inv:
            raise ValueError("Invalid or unrecognized invitation token.")
        if inv.status == "REVOKED":
            raise ValueError("This onboarding invitation has been revoked.")
        bundle = _resolve_bundle(db, inv.persona_type, require_approved=False)
        blueprint = dict(bundle.provisioning_blueprint or {})

        existing_wf_data = None
        if inv.workflow_id:
            wf = db.execute(select(OnboardingWorkflow).where(OnboardingWorkflow.id == inv.workflow_id)).scalar_one_or_none()
            if wf:
                existing_wf_data = {
                    "workflow_id": wf.id,
                    "stage": wf.stage,
                    "legal_gate_status": wf.legal_gate_status,
                    "attribution_id": wf.attribution_id,
                    "granted_rbac_tier": wf.granted_rbac_tier,
                    "intake_payload": wf.intake_payload or {},
                }

        return {
            "token": inv.token,
            "status": inv.status,
            "workflow_id": inv.workflow_id,
            "existing_workflow": existing_wf_data,
            "persona_type": bundle.persona_type,
            "bundle_name": bundle.name,
            "granted_rbac_tier": bundle.granted_rbac_tier,
            "required_agreements": bundle.required_agreements,
            "entitlements": bundle.entitlements,
            "promo_offer": {
                "subscription_fee_waived": bool((bundle.entitlements or {}).get("subscription_fee_waived", False)),
                "promo_code": (bundle.entitlements or {}).get("subscription_promo_code", ""),
                "banner_text": (bundle.entitlements or {}).get("subscription_promo_label", ""),
            },
            "preview_blueprint": blueprint,
            "candidate_name": inv.candidate_name,
            "organization_name": inv.organization_name,
            "candidate_email": inv.candidate_email,
            "jurisdiction": inv.jurisdiction,
            "territory_focus": inv.territory_focus,
            "parent_partner_code": inv.parent_partner_code,
        }
    finally:
        db.close()


def submit_self_onboarding_package(
    invite_token: str,
    candidate_name: str,
    organization_name: str,
    candidate_email: str,
    phone: str,
    jurisdiction: str,
    territory_focus: str,
    tax_form_type: str,
    tax_id_last4: str,
    payout_method: str,
    payout_details_masked: str,
    parent_partner_code: str,
    ip_policy_acknowledged: bool,
    tax_file_name: str,
    tax_file_bytes: bytes,
    tax_file_content_type: str,
    nda_file_name: str,
    nda_file_bytes: bytes,
    nda_file_content_type: str,
) -> Dict[str, Any]:
    if not invite_token or not invite_token.strip():
        raise ValueError("A valid Step 1 Interviewer Invitation Token is required.")
    if not ip_policy_acknowledged:
        raise ValueError("Commercial Sales IP Governance & Confidentiality attestation is required.")

    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        inv = db.execute(select(PartnerInvitation).where(PartnerInvitation.token == invite_token.strip())).scalar_one_or_none()
        if not inv:
            raise ValueError("Invalid invitation token. Partner classification is locked to interviewer assignment.")
        if inv.status == "REVOKED":
            raise ValueError("This invitation token has been revoked.")

        existing_wf = None
        if inv.workflow_id:
            existing_wf = db.execute(select(OnboardingWorkflow).where(OnboardingWorkflow.id == inv.workflow_id)).scalar_one_or_none()
            if existing_wf and (existing_wf.intake_payload or {}).get("documents_locked"):
                raise ValueError("Documents have already been approved and cryptographically locked (Stage 3+).")

        prev_payload = dict(existing_wf.intake_payload or {}) if existing_wf else {}
        bundle = _resolve_bundle(db, inv.persona_type, require_approved=False)
        wf_id = existing_wf.id if existing_wf else f"onb_{uuid.uuid4().hex[:12]}"
        pt_row = db.execute(select(PersonaTrackConfig).where(PersonaTrackConfig.persona_code == bundle.persona_type)).scalar_one_or_none()
        prefix = (pt_row.attribution_prefix if pt_row and pt_row.attribution_prefix else {
            "PARTNER_EMPLOYEE": "EMP",
            "PARTNER_INDEPENDENT_TEAM": "TEAM",
            "PARTNER_ASSOCIATE": "ASC",
            "CONTRACTOR": "CON",
            "CLIENT": "CLI",
        }.get(bundle.persona_type, "PTR"))
        attr_id = existing_wf.attribution_id if existing_wf else f"CDS-{prefix}-{uuid.uuid4().hex[:6].upper()}"
        revision_num = int(prev_payload.get("submission_revision", 0)) + 1

        tax_sha = prev_payload.get("tax_file_sha256", "")
        tax_uri = prev_payload.get("tax_file_uri", "")
        effective_tax_name = prev_payload.get("tax_file_name", "")
        if tax_file_bytes:
            tax_sha = hashlib.sha256(tax_file_bytes).hexdigest()
            effective_tax_name = Path(tax_file_name or "tax_doc.pdf").name
            tax_uri = upload_raw_document(
                "legal-documents",
                f"{wf_id}/rev{revision_num}_tax_{effective_tax_name}",
                tax_file_bytes,
                content_type=tax_file_content_type or "application/pdf",
            )

        nda_sha = prev_payload.get("nda_file_sha256", "")
        nda_uri = prev_payload.get("nda_file_uri", "")
        effective_nda_name = prev_payload.get("nda_file_name", "")
        if nda_file_bytes:
            nda_sha = hashlib.sha256(nda_file_bytes).hexdigest()
            effective_nda_name = Path(nda_file_name or "signed_nda.pdf").name
            nda_uri = upload_raw_document(
                "legal-documents",
                f"{wf_id}/rev{revision_num}_nda_{effective_nda_name}",
                nda_file_bytes,
                content_type=nda_file_content_type or "application/pdf",
            )

        if not nda_uri:
            raise ValueError("Countersigned NDA document upload is required.")

        now_iso = datetime.now(timezone.utc).isoformat()
        effective_parent = inv.parent_partner_code or parent_partner_code.strip()
        stamps = dict(prev_payload.get("stage_timestamps") or {})
        stamps["stage_1_assigned"] = stamps.get("stage_1_assigned") or (inv.created_at.isoformat() if inv.created_at else now_iso)
        stamps[f"stage_2_submitted_rev_{revision_num}"] = now_iso

        intake_payload = {
            **prev_payload,
            "invite_token": inv.token,
            "assigned_class_name": bundle.name,
            "organization_name": organization_name.strip() or inv.organization_name,
            "phone": phone.strip(),
            "territory_focus": territory_focus.strip() or inv.territory_focus,
            "parent_partner_code": effective_parent,
            "tax_form_type": tax_form_type.strip(),
            "tax_id_last4": tax_id_last4.strip()[-4:] if tax_id_last4.strip() else prev_payload.get("tax_id_last4", ""),
            "tax_file_name": effective_tax_name,
            "tax_file_uri": tax_uri,
            "tax_file_sha256": tax_sha,
            "payout_method": payout_method.strip(),
            "payout_details_masked": payout_details_masked.strip(),
            "nda_file_name": effective_nda_name,
            "nda_file_uri": nda_uri,
            "nda_file_sha256": nda_sha,
            "ip_policy_acknowledged": True,
            "subscription_fee_waived": bool((bundle.entitlements or {}).get("subscription_fee_waived", False)),
            "subscription_promo_code": (bundle.entitlements or {}).get("subscription_promo_code", ""),
            "subscription_promo_label": (bundle.entitlements or {}).get("subscription_promo_label", ""),
            "submission_revision": revision_num,
            "documents_locked": False,
            "requeue_notice": None,
            "stage_timestamps": stamps,
        }

        if existing_wf:
            existing_wf.candidate_name = candidate_name.strip() or inv.candidate_name
            existing_wf.candidate_email = candidate_email.strip() or inv.candidate_email
            existing_wf.jurisdiction = jurisdiction.strip() or inv.jurisdiction or "US-FL"
            existing_wf.stage = "STAGE_2_DOCS_SUBMITTED"
            existing_wf.legal_gate_status = f"RESUBMITTED_REV_{revision_num}_AWAITING_STEP_3" if revision_num > 1 else "AWAITING_STEP_3_REVIEW"
            existing_wf.legal_artifact_uri = nda_uri
            existing_wf.legal_sha256 = nda_sha
            existing_wf.intake_payload = intake_payload
            existing_wf.updated_at = datetime.now(timezone.utc)
            wf = existing_wf
        else:
            wf = OnboardingWorkflow(
                id=wf_id,
                bundle_code=bundle.code,
                persona_type=bundle.persona_type,
                candidate_name=candidate_name.strip() or inv.candidate_name,
                candidate_email=candidate_email.strip() or inv.candidate_email,
                jurisdiction=jurisdiction.strip() or inv.jurisdiction or "US-FL",
                stage="STAGE_2_DOCS_SUBMITTED",
                intake_payload=intake_payload,
                legal_gate_status="AWAITING_STEP_3_REVIEW",
                legal_artifact_uri=nda_uri,
                legal_sha256=nda_sha,
                attribution_id=attr_id,
                granted_rbac_tier=0,
            )
            db.add(wf)

        inv.status = "STAGE_2_DOCS_SUBMITTED"
        inv.workflow_id = wf_id
        db.commit()

        snapshot_uri = upload_snapshot_blob(
            "asset-snapshots",
            f"workflows/{wf_id}_stage2_rev{revision_num}.json",
            {
                "stage": "STAGE_2_DOCS_SUBMITTED",
                "revision": revision_num,
                "workflow_id": wf_id,
                "invite_token": inv.token,
                "persona_type": bundle.persona_type,
                "candidate_name": wf.candidate_name,
                "nda_sha256": nda_sha,
                "tax_sha256": tax_sha,
            },
        )

        default_benefit = {
            "PARTNER_INDEPENDENT_TEAM": "ROI_REVENUE_GROWTH",
            "PARTNER_ASSOCIATE": "SALES_VELOCITY",
            "PARTNER_EMPLOYEE": "SALES_VELOCITY",
            "CONTRACTOR": "CUSTOMER_SUCCESS",
            "CLIENT": "CUSTOMER_SUCCESS",
        }.get(bundle.persona_type, "ROI_REVENUE_GROWTH")
        grd = _upsert_governance_request_document(
            db=db,
            request_type="PARTNER_COMPLIANCE_AND_PROVISIONING",
            target_entity_id=wf_id,
            target_entity_label=f"{wf.candidate_name} ({bundle.name})",
            requested_by=wf.candidate_email,
            corporate_benefit_category=default_benefit,
            expected_kpi_impact=f"Territory expansion ({wf.jurisdiction}) & {bundle.persona_type} channel activation",
            business_justification=f"Onboarding Rev {revision_num} submitted with executed NDA & Tax compliance artifacts.",
            decision_status="PENDING_APPROVAL",
        )
        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=wf_id,
            actor=wf.candidate_email,
            action=f"STAGE_2_DOCS_SUBMITTED_REV_{revision_num}",
            details={"invite_token": inv.token, "revision": revision_num, "governance_doc_id": grd["doc_id"]},
            snapshot_uri=snapshot_uri,
        ))
        db.commit()

        return {
            "workflow_id": wf_id,
            "revision": revision_num,
            "invite_token": inv.token,
            "bundle_name": bundle.name,
            "persona_type": bundle.persona_type,
            "candidate_name": wf.candidate_name,
            "stage": wf.stage,
            "legal_gate_status": wf.legal_gate_status,
            "attribution_id": attr_id,
            "nda_sha256": nda_sha,
            "tax_sha256": tax_sha,
            "snapshot_uri": snapshot_uri,
        }
    finally:
        db.close()


def requeue_for_missing_or_erroneous_docs(
    workflow_id: str,
    flagged_items: List[str],
    reason: str,
    reviewer: str = PRINCIPAL_ADMIN_IDENTITY,
) -> Dict[str, Any]:
    if not reason or not reason.strip():
        raise ValueError("Please specify what is missing or erroneous so the partner can remediate it.")

    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        wf = db.execute(select(OnboardingWorkflow).where(OnboardingWorkflow.id == workflow_id)).scalar_one_or_none()
        if not wf:
            raise ValueError(f"Workflow '{workflow_id}' not found.")

        payload = dict(wf.intake_payload or {})
        if payload.get("documents_locked"):
            raise ValueError("Cannot re-queue: documents have already been approved and locked in Step 3.")

        now_iso = datetime.now(timezone.utc).isoformat()
        requeue_count = int(payload.get("requeue_count", 0)) + 1
        requeue_record = {
            "requeue_number": requeue_count,
            "flagged_items": flagged_items or ["Document Remediation Required"],
            "reason": reason.strip(),
            "flagged_by": reviewer,
            "flagged_at_utc": now_iso,
        }

        history = list(payload.get("requeue_history") or [])
        history.append(requeue_record)

        payload["documents_locked"] = False
        payload["requeue_count"] = requeue_count
        payload["requeue_notice"] = requeue_record
        payload["requeue_history"] = history
        stamps = dict(payload.get("stage_timestamps") or {})
        stamps[f"stage_3_5_requeued_{requeue_count}"] = now_iso
        payload["stage_timestamps"] = stamps

        wf.intake_payload = payload
        wf.stage = "STAGE_3_5_REQUEUE_DOCS"
        wf.legal_gate_status = "REQUEUED_MISSING_OR_ERRONEOUS_DOCS"
        wf.updated_at = datetime.now(timezone.utc)

        inv = db.execute(select(PartnerInvitation).where(PartnerInvitation.workflow_id == wf.id)).scalar_one_or_none()
        if inv:
            inv.status = "STAGE_3_5_REQUEUE_DOCS"

        req_uri = upload_snapshot_blob(
            "asset-snapshots",
            f"workflows/{wf.id}_stage3_5_requeue_{requeue_count}.json",
            {
                "stage": "STAGE_3_5_REQUEUE_DOCS",
                "workflow_id": wf.id,
                "candidate_name": wf.candidate_name,
                "candidate_email": wf.candidate_email,
                "requeue_record": requeue_record,
            },
        )

        grd = _upsert_governance_request_document(
            db=db,
            request_type="PARTNER_COMPLIANCE_AND_PROVISIONING",
            target_entity_id=wf.id,
            target_entity_label=f"{wf.candidate_name} ({wf.persona_type})",
            requested_by=wf.candidate_email,
            corporate_benefit_category="COMPLIANCE_IP_SHIELD",
            decision_status="REQUEUED_REMEDIATION",
            decision_reason=f"Step 3.5 Re-Queue ({', '.join(flagged_items)}): {reason.strip()}",
            decided_by=reviewer,
        )
        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=wf.id,
            actor=reviewer,
            action="STAGE_3_5_REQUEUED_MISSING_OR_ERRONEOUS_DOCS",
            details={**requeue_record, "governance_doc_id": grd["doc_id"]},
            snapshot_uri=req_uri,
        ))
        db.commit()

        return {
            "workflow_id": wf.id,
            "stage": wf.stage,
            "legal_gate_status": wf.legal_gate_status,
            "requeue_notice": requeue_record,
            "partner_remediation_url": f"/onboard?invite={payload.get('invite_token', '')}",
            "snapshot_uri": req_uri,
        }
    finally:
        db.close()


def lock_reviewed_documents(
    workflow_id: str,
    reviewer: str = PRINCIPAL_ADMIN_IDENTITY,
    notes: str = "",
    corporate_benefit_category: str = "ROI_REVENUE_GROWTH",
    expected_kpi_impact: str = "",
) -> Dict[str, Any]:
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        wf = db.execute(select(OnboardingWorkflow).where(OnboardingWorkflow.id == workflow_id)).scalar_one_or_none()
        if not wf:
            raise ValueError(f"Workflow '{workflow_id}' not found.")

        payload = dict(wf.intake_payload or {})
        if wf.stage == "STAGE_3_5_REQUEUE_DOCS":
            raise ValueError("Cannot approve & lock while workflow is in Step 3.5 Re-Queue awaiting partner document re-submission.")
        if payload.get("documents_locked"):
            raise ValueError("Documents are already approved and locked (Stage 3 complete).")
        if not payload.get("nda_file_uri"):
            raise ValueError("Missing Executed NDA document. Use Step 3.5 Re-Queue instead.")

        now_iso = datetime.now(timezone.utc).isoformat()
        seal_input = f"{wf.id}|{wf.persona_type}|{payload.get('nda_file_sha256','')}|{payload.get('tax_file_sha256','')}|{now_iso}"
        vault_seal_sha256 = hashlib.sha256(seal_input.encode("utf-8")).hexdigest()

        payload["documents_locked"] = True
        payload["docs_approved"] = True
        payload["locked_at_utc"] = now_iso
        payload["locked_by"] = reviewer
        payload["vault_seal_sha256"] = vault_seal_sha256
        payload["stage_3_notes"] = notes
        payload["requeue_notice"] = None
        stamps = dict(payload.get("stage_timestamps") or {})
        stamps["stage_3_approved_and_locked"] = now_iso
        payload["stage_timestamps"] = stamps

        wf.intake_payload = payload
        wf.stage = "STAGE_3_APPROVED_AND_LOCKED"
        wf.legal_gate_status = "DOCS_APPROVED_AND_LOCKED"
        wf.updated_at = datetime.now(timezone.utc)

        inv = db.execute(select(PartnerInvitation).where(PartnerInvitation.workflow_id == wf.id)).scalar_one_or_none()
        if inv:
            inv.status = "STAGE_3_APPROVED_AND_LOCKED"

        lock_uri = upload_snapshot_blob(
            "asset-snapshots",
            f"workflows/{wf.id}_stage3_approved_locked.json",
            {
                "stage": "STAGE_3_APPROVED_AND_LOCKED",
                "workflow_id": wf.id,
                "persona_type": wf.persona_type,
                "nda_sha256": payload.get("nda_file_sha256", ""),
                "tax_sha256": payload.get("tax_file_sha256", ""),
                "vault_seal_sha256": vault_seal_sha256,
                "approved_and_locked_by": reviewer,
                "locked_at_utc": now_iso,
            },
        )

        grd = _upsert_governance_request_document(
            db=db,
            request_type="PARTNER_COMPLIANCE_AND_PROVISIONING",
            target_entity_id=wf.id,
            target_entity_label=f"{wf.candidate_name} ({wf.persona_type})",
            requested_by=wf.candidate_email,
            corporate_benefit_category=corporate_benefit_category,
            expected_kpi_impact=expected_kpi_impact,
            decision_status="APPROVED",
            decision_reason=notes or "All required compliance & legal artifacts verified complete and approved.",
            decided_by=reviewer,
        )
        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=wf.id,
            actor=reviewer,
            action="STAGE_3_DOCS_APPROVED_AND_LOCKED",
            details={"vault_seal_sha256": vault_seal_sha256, "notes": notes, "governance_doc_id": grd["doc_id"], "corporate_benefit": corporate_benefit_category},
            snapshot_uri=lock_uri,
        ))
        db.commit()

        return {
            "workflow_id": wf.id,
            "stage": wf.stage,
            "legal_gate_status": wf.legal_gate_status,
            "documents_locked": True,
            "vault_seal_sha256": vault_seal_sha256,
            "locked_at_utc": now_iso,
        }
    finally:
        db.close()


# STAGE 4: 100% Table-Driven Unlock of Back-End Resources & Technical Onboarding Workflow from SolutionBundle
def unlock_backend_and_technical_workflow(
    workflow_id: str,
    provisioner: str = PRINCIPAL_ADMIN_IDENTITY,
    notes: str = "",
) -> Dict[str, Any]:
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        wf = db.execute(select(OnboardingWorkflow).where(OnboardingWorkflow.id == workflow_id)).scalar_one_or_none()
        if not wf:
            raise ValueError(f"Workflow '{workflow_id}' not found.")

        payload = dict(wf.intake_payload or {})
        if not payload.get("documents_locked"):
            raise ValueError("Gate Violation: Complete Step 3 (Approve & Lock Documents) before unlocking Step 4 back-end resources.")

        bundle = db.execute(select(SolutionBundle).where(SolutionBundle.code == wf.bundle_code)).scalar_one()
        blueprint = dict(bundle.provisioning_blueprint or {})
        now_iso = datetime.now(timezone.utc).isoformat()

        payload["provisioned_rbac_role"] = blueprint.get("rbac_role", f"CDS_TIER_{bundle.granted_rbac_tier}")
        payload["applied_solution_policies"] = list(bundle.policy_ids or [])
        payload["rbac_authority_parity"] = blueprint.get("rbac_authority_owner", PRINCIPAL_ADMIN_IDENTITY)
        payload["principal_parity_rights"] = blueprint.get("principal_parity_rights", [])
        payload["provisioned_resources"] = blueprint.get("backend_resources", [])
        payload["technical_onboarding_tasks"] = [
            {**t, "status": "READY" if t.get("step") == 1 else "QUEUED"}
            for t in blueprint.get("technical_onboarding_workflow", [])
        ]
        payload["stage_4_notes"] = notes
        payload["provisioned_by"] = provisioner
        stamps = dict(payload.get("stage_timestamps") or {})
        stamps["stage_4_unlocked_active"] = now_iso
        payload["stage_timestamps"] = stamps

        wf.intake_payload = payload
        wf.granted_rbac_tier = bundle.granted_rbac_tier
        wf.stage = "STAGE_4_PROVISIONED_ACTIVE"
        wf.legal_gate_status = "ACTIVE_PROVISIONED"
        wf.updated_at = datetime.now(timezone.utc)

        inv = db.execute(select(PartnerInvitation).where(PartnerInvitation.workflow_id == wf.id)).scalar_one_or_none()
        if inv:
            inv.status = "STAGE_4_PROVISIONED_ACTIVE"

        prov_uri = upload_snapshot_blob(
            "asset-snapshots",
            f"workflows/{wf.id}_stage4_provisioned.json",
            {
                "stage": "STAGE_4_PROVISIONED_ACTIVE",
                "workflow_id": wf.id,
                "bundle_code": bundle.code,
                "persona_type": wf.persona_type,
                "attribution_id": wf.attribution_id,
                "granted_rbac_tier": wf.granted_rbac_tier,
                "rbac_role": payload["provisioned_rbac_role"],
                "applied_solution_policies": payload["applied_solution_policies"],
                "rbac_authority_parity": PRINCIPAL_ADMIN_IDENTITY,
                "principal_parity_rights": payload["principal_parity_rights"],
                "backend_resources": payload["provisioned_resources"],
                "technical_onboarding_tasks": payload["technical_onboarding_tasks"],
                "provisioned_by": provisioner,
                "provisioned_at_utc": now_iso,
            },
        )

        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=wf.id,
            actor=provisioner,
            action="STAGE_4_BACKEND_AND_TECH_WORKFLOW_UNLOCKED",
            details={
                "bundle_code": bundle.code,
                "persona_type": wf.persona_type,
                "rbac_tier": wf.granted_rbac_tier,
                "rbac_role": payload["provisioned_rbac_role"],
                "rbac_parity": PRINCIPAL_ADMIN_IDENTITY,
                "attribution_id": wf.attribution_id,
            },
            snapshot_uri=prov_uri,
        ))
        db.commit()

        return {
            "workflow_id": wf.id,
            "candidate_name": wf.candidate_name,
            "persona_type": wf.persona_type,
            "stage": wf.stage,
            "granted_rbac_tier": wf.granted_rbac_tier,
            "rbac_role": payload["provisioned_rbac_role"],
            "rbac_authority_parity": PRINCIPAL_ADMIN_IDENTITY,
            "principal_parity_rights": payload["principal_parity_rights"],
            "attribution_id": wf.attribution_id,
            "backend_resources": payload["provisioned_resources"],
            "technical_onboarding_tasks": payload["technical_onboarding_tasks"],
            "snapshot_uri": prov_uri,
        }
    finally:
        db.close()



def reject_onboarding_workflow(
    workflow_id: str,
    rejection_reason: str,
    reviewer: str = PRINCIPAL_ADMIN_IDENTITY,
    corporate_benefit_category: str = "COMPLIANCE_IP_SHIELD",
) -> Dict[str, Any]:
    if not rejection_reason or not rejection_reason.strip():
        raise ValueError("A formal rejection reason is required for the Governance Request Document.")
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        wf = db.execute(select(OnboardingWorkflow).where(OnboardingWorkflow.id == workflow_id)).scalar_one_or_none()
        if not wf:
            raise ValueError(f"Workflow '{workflow_id}' not found.")
        wf.stage = "STAGE_3_REJECTED"
        wf.legal_gate_status = "REJECTED"
        wf.granted_rbac_tier = 0
        wf.updated_at = datetime.now(timezone.utc)
        payload = dict(wf.intake_payload or {})
        payload["rejection_reason"] = rejection_reason.strip()
        wf.intake_payload = payload

        grd = _upsert_governance_request_document(
            db=db,
            request_type="PARTNER_COMPLIANCE_AND_PROVISIONING",
            target_entity_id=wf.id,
            target_entity_label=f"{wf.candidate_name} ({wf.persona_type})",
            requested_by=wf.candidate_email,
            corporate_benefit_category=corporate_benefit_category,
            decision_status="REJECTED",
            decision_reason=rejection_reason.strip(),
            decided_by=reviewer,
        )
        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=wf.id,
            actor=reviewer,
            action="STAGE_3_WORKFLOW_REJECTED",
            details={"rejection_reason": rejection_reason.strip(), "governance_doc_id": grd["doc_id"]},
            snapshot_uri=grd["document_uri"],
        ))
        db.commit()
        return {"workflow_id": wf.id, "stage": wf.stage, "governance_request_document": grd}
    finally:
        db.close()



import csv
import io
import re


def _normalize_sql_identifier(raw: str) -> str:
    """Converts PascalCase / camelCase / spaced / numeric SQL column or table names into canonical snake_case (POL-NAM-001)."""
    s = (raw or "").strip().strip("[]`\"")
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    if not s:
        return "unnamed_field"
    if s[0].isdigit():
        s = f"col_{s}"
    return s


def _humanize_heading(raw: str) -> str:
    """Generates Title Case Business Heading per POL-HDG-001."""
    clean = (raw or "").strip().strip("[]`\"")
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", clean)
    spaced = spaced.replace("_", " ").strip()
    words = []
    acronyms = {"id", "tin", "ein", "ssn", "nda", "api", "url", "uri", "uuid", "ip", "sla", "kpi", "roi", "dba", "ach", "utc"}
    for w in spaced.split():
        if w.lower() in acronyms:
            words.append(w.upper())
        else:
            words.append(w.capitalize())
    return " ".join(words) or "Unnamed Attribute"


def _map_sql_type_and_governance(row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Maps an INFORMATION_SCHEMA.COLUMNS row into canonical CDS data_type, validation_rule,
    policy_id (POL-NUM-001, POL-NAM-001, POL-LEG-001), security_id, and classification.
    """
    col_raw = str(row.get("COLUMN_NAME") or row.get("column_name") or "").strip()
    sql_type = str(row.get("DATA_TYPE") or row.get("data_type") or "nvarchar").strip().lower()
    is_null_raw = str(row.get("IS_NULLABLE") or row.get("is_nullable") or "YES").strip().upper()
    nullable = is_null_raw in ("YES", "TRUE", "1", "Y")

    def _to_int(val: Any) -> Optional[int]:
        if val is None:
            return None
        sv = str(val).strip()
        if not sv or sv.upper() in ("NULL", "NONE", "NAN", "N/A"):
            return None
        try:
            return int(float(sv))
        except ValueError:
            return None

    char_max = _to_int(row.get("CHARACTER_MAXIMUM_LENGTH") or row.get("character_maximum_length"))
    char_oct = _to_int(row.get("CHARACTER_OCTET_LENGTH") or row.get("character_octet_length"))
    num_prec = _to_int(row.get("NUMERIC_PRECISION") or row.get("numeric_precision"))
    num_radix = _to_int(row.get("NUMERIC_PRECISION_RADIX") or row.get("numeric_precision_radix"))
    num_scale = _to_int(row.get("NUMERIC_SCALE") or row.get("numeric_scale"))
    dt_prec = _to_int(row.get("DATETIME_PRECISION") or row.get("datetime_precision"))

    validation_rule: Dict[str, Any] = {
        "nullable": nullable,
        "source_sql_type": sql_type,
    }
    if char_max is not None:
        validation_rule["character_maximum_length"] = char_max
    if char_oct is not None:
        validation_rule["character_octet_length"] = char_oct
    if num_prec is not None:
        validation_rule["numeric_precision"] = num_prec
    if num_radix is not None:
        validation_rule["numeric_precision_radix"] = num_radix
    if num_scale is not None:
        validation_rule["numeric_scale"] = num_scale
    if dt_prec is not None:
        validation_rule["datetime_precision"] = dt_prec

    # Canonical Type & Policy Assignment
    if sql_type in ("decimal", "numeric", "money", "smallmoney"):
        p = num_prec or 18
        sc = num_scale if num_scale is not None else 4
        canonical_type = f"decimal({p},{sc})"
        policy_id = "POL-NUM-001"
        classification = "FINANCIAL"
    elif sql_type in ("float", "real"):
        canonical_type = f"float({num_prec})" if num_prec else "float"
        policy_id = "POL-NUM-001"
        classification = "COMMERCIAL_RESTRICTED"
    elif sql_type in ("int", "bigint", "smallint", "tinyint"):
        canonical_type = sql_type
        policy_id = "POL-NUM-001"
        classification = "COMMERCIAL_RESTRICTED"
    elif sql_type in ("bit", "boolean"):
        canonical_type = "boolean"
        policy_id = "POL-NAM-001"
        classification = "COMMERCIAL_RESTRICTED"
    elif sql_type in ("date", "datetime", "datetime2", "smalldatetime", "datetimeoffset", "time", "timestamp"):
        canonical_type = f"{sql_type}({dt_prec})" if dt_prec is not None else sql_type
        policy_id = "POL-NAM-001"
        classification = "COMMERCIAL_RESTRICTED"
    elif sql_type == "uniqueidentifier":
        canonical_type = "uuid"
        policy_id = "POL-NAM-001"
        classification = "COMMERCIAL_RESTRICTED"
    elif sql_type in ("varbinary", "binary", "image"):
        canonical_type = f"binary({char_max})" if char_max and char_max > 0 else "binary"
        policy_id = "POL-LEG-001"
        classification = "LEGAL_GATE"
    else:
        if char_max is not None and char_max > 0:
            canonical_type = f"string({char_max})"
        elif char_max == -1:
            canonical_type = "text(max)"
        else:
            canonical_type = "string"
        policy_id = "POL-NAM-001"
        classification = "COMMERCIAL_RESTRICTED"

    # Intelligent PII / Financial / Security ID heuristic detection from column name
    low_name = col_raw.lower()
    security_id = "SEC-COM-10"
    if any(k in low_name for k in ("ssn", "social_security", "tax_id", "tin", "ein", "routing", "bank_account", "iban", "credit_card", "salary", "rate", "price", "cost", "amount", "total", "balance")):
        security_id = "SEC-FIN-25"
        classification = "FINANCIAL"
        if sql_type in ("varchar", "nvarchar", "char", "nchar") and any(k in low_name for k in ("ssn", "tin", "ein", "tax", "zip", "postal", "account", "routing")):
            policy_id = "POL-NUM-001"
    elif any(k in low_name for k in ("email", "phone", "mobile", "first_name", "last_name", "full_name", "address", "birth", "dob", "national_id")):
        security_id = "SEC-PII-20"
        classification = "PII_STANDARD"
    elif any(k in low_name for k in ("password", "secret", "token", "hash", "salt", "nda", "contract", "agreement")):
        security_id = "SEC-LEG-30"
        classification = "LEGAL_GATE"

    return {
        "canonical_type": canonical_type,
        "policy_id": policy_id,
        "security_id": security_id,
        "classification": classification,
        "validation_rule": validation_rule,
        "nullable": nullable,
    }


def _json_type_to_sql_row(prop_name: str, prop_spec: Any, required_set: set) -> Dict[str, Any]:
    """Converts an OpenAPI 3.x / JSON Schema property or sample JSON value into a normalized INFORMATION_SCHEMA-compatible row."""
    if not isinstance(prop_spec, dict):
        # Infer from sample JSON primitive value
        if isinstance(prop_spec, bool):
            dt = "bit"
        elif isinstance(prop_spec, int):
            dt = "int"
        elif isinstance(prop_spec, float):
            dt = "decimal"
        else:
            dt = "nvarchar"
        return {
            "COLUMN_NAME": prop_name,
            "IS_NULLABLE": "YES",
            "DATA_TYPE": dt,
            "CHARACTER_MAXIMUM_LENGTH": 255 if dt == "nvarchar" else None,
            "NUMERIC_PRECISION": 18 if dt == "decimal" else None,
            "NUMERIC_SCALE": 4 if dt == "decimal" else None,
        }

    jtype = prop_spec.get("type", "string")
    if isinstance(jtype, list):
        nullable = "null" in jtype
        jtype = next((t for t in jtype if t != "null"), "string")
    else:
        nullable = bool(prop_spec.get("nullable", prop_name not in required_set))

    fmt = str(prop_spec.get("format") or "").lower()
    max_len = prop_spec.get("maxLength")
    if jtype == "integer":
        dt = "bigint" if fmt == "int64" else "int"
    elif jtype == "number":
        dt = "decimal" if fmt in ("decimal", "money", "currency") else "float"
    elif jtype == "boolean":
        dt = "bit"
    elif jtype == "array" or jtype == "object":
        dt = "nvarchar"
        max_len = -1
    else:
        if fmt in ("date", "date-time"):
            dt = "datetime2" if fmt == "date-time" else "date"
        elif fmt == "uuid":
            dt = "uniqueidentifier"
        else:
            dt = "nvarchar"

    return {
        "COLUMN_NAME": prop_name,
        "IS_NULLABLE": "YES" if nullable else "NO",
        "DATA_TYPE": dt,
        "CHARACTER_MAXIMUM_LENGTH": max_len,
        "NUMERIC_PRECISION": 18 if dt == "decimal" else None,
        "NUMERIC_SCALE": 4 if dt == "decimal" else None,
        "DATETIME_PRECISION": 3 if dt == "datetime2" else None,
    }


def parse_schema_rows_from_text(raw_text: str) -> List[Dict[str, Any]]:
    """
    Universal Multi-Source Schema Parser supporting:
      1. SQL INFORMATION_SCHEMA.COLUMNS (CSV, TSV from SSMS, Pipe, Semicolon)
      2. OpenAPI 3.x / Swagger JSON (components.schemas.*.properties)
      3. JSON Schema (top-level properties + required)
      4. Salesforce sObject Describe JSON (fields array)
      5. Sample REST API / AWS S3 / Azure Blob JSON payload (infers fields & types)
      6. SQL CREATE TABLE DDL statements
    """
    cleaned = (raw_text or "").strip().lstrip("﻿")
    if not cleaned:
        raise ValueError("Schema input payload is empty.")

    # 1. JSON Family (OpenAPI 3.x, JSON Schema, Salesforce Describe, Array of Rows, or Sample JSON Record)
    if cleaned.startswith("[") or cleaned.startswith("{"):
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            if parsed and isinstance(parsed[0], dict):
                # Check if array of INFORMATION_SCHEMA rows vs array of sample API objects
                if any(k in parsed[0] for k in ("COLUMN_NAME", "column_name")):
                    return [dict(r) for r in parsed if isinstance(r, dict)]
                sample_obj = parsed[0]
                return [_json_type_to_sql_row(k, v, set()) for k, v in sample_obj.items()]
            raise ValueError("JSON array must contain objects.")

        if isinstance(parsed, dict):
            # A. OpenAPI 3.x components.schemas
            schemas = ((parsed.get("components") or {}).get("schemas")) or parsed.get("definitions")
            if isinstance(schemas, dict) and schemas:
                out_rows: List[Dict[str, Any]] = []
                for schema_name, schema_def in schemas.items():
                    if not isinstance(schema_def, dict):
                        continue
                    props = schema_def.get("properties") or {}
                    req_set = set(schema_def.get("required") or [])
                    for prop_name, prop_spec in props.items():
                        col_key = f"{schema_name}_{prop_name}" if len(schemas) > 1 else prop_name
                        out_rows.append(_json_type_to_sql_row(col_key, prop_spec, req_set))
                if out_rows:
                    return out_rows

            # B. JSON Schema with top-level properties
            if isinstance(parsed.get("properties"), dict):
                req_set = set(parsed.get("required") or [])
                return [_json_type_to_sql_row(k, v, req_set) for k, v in parsed["properties"].items()]

            # C. Salesforce sObject Describe JSON (fields: [{name, type, length, precision, scale, nillable}])
            if isinstance(parsed.get("fields"), list):
                sfdc_rows: List[Dict[str, Any]] = []
                for f in parsed["fields"]:
                    if not isinstance(f, dict) or not f.get("name"):
                        continue
                    sfdc_rows.append({
                        "COLUMN_NAME": f["name"],
                        "IS_NULLABLE": "YES" if f.get("nillable", True) else "NO",
                        "DATA_TYPE": f.get("type", "string"),
                        "CHARACTER_MAXIMUM_LENGTH": f.get("length"),
                        "NUMERIC_PRECISION": f.get("precision"),
                        "NUMERIC_SCALE": f.get("scale"),
                    })
                if sfdc_rows:
                    return sfdc_rows

            # D. Explicit columns/rows wrapper
            if isinstance(parsed.get("columns"), list) or isinstance(parsed.get("rows"), list):
                arr = parsed.get("columns") or parsed.get("rows")
                return [dict(r) for r in arr if isinstance(r, dict)]

            # E. Sample REST API / S3 / Blob JSON document
            return [_json_type_to_sql_row(k, v, set()) for k, v in parsed.items()]

    # 2. SQL CREATE TABLE DDL detection
    if re.search(r"^\s*CREATE\s+TABLE", cleaned, flags=re.IGNORECASE):
        ddl_rows: List[Dict[str, Any]] = []
        body_match = re.search(r"\((.*)\)", cleaned, flags=re.DOTALL)
        body = body_match.group(1) if body_match else cleaned
        for line in body.splitlines():
            ln = line.strip().rstrip(",")
            if not ln or ln.upper().startswith(("CONSTRAINT", "PRIMARY KEY", "FOREIGN KEY", "UNIQUE", "INDEX", "KEY ", "--", "/*")):
                continue
            m = re.match(r'^[\["`]?([A-Za-z0-9_]+)[\]"`]?\s+([A-Za-z0-9_]+)(?:\s*\((\d+)(?:\s*,\s*(\d+))?\))?(.*)$', ln)
            if m:
                col_n, dt_n, p1, p2, rest = m.groups()
                is_null = "NO" if "NOT NULL" in (rest or "").upper() else "YES"
                ddl_rows.append({
                    "COLUMN_NAME": col_n,
                    "IS_NULLABLE": is_null,
                    "DATA_TYPE": dt_n,
                    "CHARACTER_MAXIMUM_LENGTH": p1 if dt_n.lower() in ("varchar", "nvarchar", "char", "nchar", "varbinary", "binary") else None,
                    "NUMERIC_PRECISION": p1 if dt_n.lower() in ("decimal", "numeric", "float", "int", "bigint") else None,
                    "NUMERIC_SCALE": p2 if p2 is not None else None,
                })
        if ddl_rows:
            return ddl_rows

    # 3. Delimited Text (TSV from SSMS, Pipe, Semicolon, or CSV)
    first_line = cleaned.splitlines()[0]
    if "	" in first_line:
        delim = "	"
    elif "|" in first_line and "," not in first_line:
        delim = "|"
    elif ";" in first_line and "," not in first_line:
        delim = ";"
    else:
        delim = ","

    reader = csv.DictReader(io.StringIO(cleaned), delimiter=delim)
    rows: List[Dict[str, Any]] = []
    for r in reader:
        norm_row = {(k or "").strip().strip("[]"): (v.strip() if isinstance(v, str) else v) for k, v in r.items() if k is not None}
        if any(norm_row.values()):
            rows.append(norm_row)
    return rows


def bulk_import_information_schema(
    rows: List[Dict[str, Any]],
    domain_namespace: str = "erp",
    source_system: str = "AdventureWorks2019",
    target_table_code: str = "",
    target_table_name: str = "",
    target_domain: str = "ERP_INGESTION",
    client_scope: str = "GLOBAL_CORE",
    initial_status: str = "PENDING",
    corporate_benefit_category: str = "CUSTOMER_SUCCESS",
    actor: str = PRINCIPAL_ADMIN_IDENTITY,
) -> Dict[str, Any]:
    """
    Bulk-ingests INFORMATION_SCHEMA.COLUMNS metadata into the Global CDS Data Dictionary:
      - Normalizes COLUMN_NAME into `<domain_namespace>.<snake_case>` (POL-NAM-001)
      - Generates Title Case labels (POL-HDG-001)
      - Preserves SQL precision, scale, max_length, octet_length, datetime_precision, and nullability
      - Auto-assigns Policy ID (POL-NUM-001, POL-NAM-001, POL-LEG-001) and Security ID (SEC-FIN-25, SEC-PII-20, SEC-COM-10, SEC-LEG-30)
      - Optionally creates or updates a ComposedTable containing all imported columns
      - Generates a GovernanceRequestDocument (`GRD-...`) tied to the specified Corporate Benefit
    """
    if not rows:
        raise ValueError("No schema rows found to import.")

    ns = _normalize_sql_identifier(domain_namespace) or "erp"
    scope_val = (client_scope or "GLOBAL_CORE").strip().upper()
    norm_status = (initial_status or "PENDING").strip().upper()
    if norm_status not in ("APPROVED", "PENDING", "DEPRECATED"):
        norm_status = "PENDING"

    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        created_items: List[Dict[str, Any]] = []
        updated_items: List[Dict[str, Any]] = []
        all_imported_codes: List[str] = []
        batch_seen: Dict[str, DataItem] = {}

        for idx, raw_row in enumerate(rows, start=1):
            col_name = str(raw_row.get("COLUMN_NAME") or raw_row.get("column_name") or "").strip()
            if not col_name:
                continue
            snake_col = _normalize_sql_identifier(col_name)
            item_code = f"{ns}.{snake_col}"
            label = _humanize_heading(col_name)
            mapped = _map_sql_type_and_governance(raw_row)
            desc = (
                f"Imported from {source_system} [{col_name}] • SQL Type: {mapped['validation_rule'].get('source_sql_type')} "
                f"• Nullable: {'YES' if mapped['nullable'] else 'NO'}"
            )

            existing = batch_seen.get(item_code) or db.execute(select(DataItem).where(DataItem.code == item_code)).scalar_one_or_none()
            if existing:
                existing.data_type = mapped["canonical_type"]
                existing.policy_id = mapped["policy_id"]
                existing.security_id = mapped["security_id"]
                existing.classification = mapped["classification"]
                existing.client_scope = scope_val
                existing.validation_rule = mapped["validation_rule"]
                existing.description = desc
                updated_items.append({
                    "code": item_code,
                    "label": existing.label,
                    "type": existing.data_type,
                    "policy_id": existing.policy_id,
                    "security_id": existing.security_id,
                    "status": existing.status,
                })
            else:
                new_item = DataItem(
                    id=f"di_{uuid.uuid4().hex[:12]}",
                    code=item_code,
                    label=label,
                    data_type=mapped["canonical_type"],
                    classification=mapped["classification"],
                    policy_id=mapped["policy_id"],
                    security_id=mapped["security_id"],
                    client_scope=scope_val,
                    status=norm_status,
                    validation_rule=mapped["validation_rule"],
                    description=desc,
                )
                db.add(new_item)
                batch_seen[item_code] = new_item
                created_items.append({
                    "code": item_code,
                    "label": label,
                    "type": mapped["canonical_type"],
                    "policy_id": mapped["policy_id"],
                    "security_id": mapped["security_id"],
                    "status": norm_status,
                })

            if item_code not in all_imported_codes:
                all_imported_codes.append(item_code)

        if not all_imported_codes:
            raise ValueError("No valid COLUMN_NAME entries were found in the uploaded schema.")

        composed_table_info = None
        clean_tbl_code = _normalize_sql_identifier(target_table_code) if target_table_code.strip() else ""
        if clean_tbl_code:
            if not clean_tbl_code.startswith("tbl_"):
                clean_tbl_code = f"tbl_{clean_tbl_code}"
            tbl = db.execute(select(ComposedTable).where(ComposedTable.code == clean_tbl_code)).scalar_one_or_none()
            if tbl:
                merged = list(tbl.item_codes or [])
                for c in all_imported_codes:
                    if c not in merged:
                        merged.append(c)
                tbl.item_codes = merged
                tbl.status = norm_status
            else:
                tbl = ComposedTable(
                    id=f"ct_{uuid.uuid4().hex[:12]}",
                    code=clean_tbl_code,
                    name=target_table_name.strip() or _humanize_heading(clean_tbl_code.replace("tbl_", "")),
                    domain=(target_domain or "ERP_INGESTION").strip().upper(),
                    item_codes=all_imported_codes,
                    governance_tier=20,
                    policy_id="POL-NAM-001",
                    security_id="SEC-COM-10",
                    status=norm_status,
                    description=f"Schema imported from {source_system} ({len(all_imported_codes)} columns).",
                )
                db.add(tbl)
            composed_table_info = {"code": tbl.code, "name": tbl.name, "column_count": len(tbl.item_codes)}

        grd = _upsert_governance_request_document(
            db=db,
            request_type="BULK_SCHEMA_INGESTION",
            target_entity_id=clean_tbl_code or f"schema_{ns}_{uuid.uuid4().hex[:6]}",
            target_entity_label=f"{source_system} -> {ns}.* ({len(all_imported_codes)} columns)",
            requested_by=actor,
            corporate_benefit_category=corporate_benefit_category,
            expected_kpi_impact=f"Automated ingestion of {len(all_imported_codes)} schema elements into CDS-DD-GLOBAL",
            business_justification=f"Bulk INFORMATION_SCHEMA.COLUMNS import from {source_system} ({len(created_items)} created, {len(updated_items)} updated).",
            decision_status="APPROVED" if norm_status == "APPROVED" else "PENDING_APPROVAL",
            decision_reason="Auto-approved at ingestion" if norm_status == "APPROVED" else "Queued for Data Dictionary governance sign-off",
            decided_by=actor if norm_status == "APPROVED" else "",
        )

        snap_uri = upload_snapshot_blob(
            "asset-snapshots",
            f"schema-imports/{ns}_{uuid.uuid4().hex[:8]}.json",
            {
                "source_system": source_system,
                "domain_namespace": ns,
                "client_scope": scope_val,
                "created_count": len(created_items),
                "updated_count": len(updated_items),
                "composed_table": composed_table_info,
                "governance_doc_id": grd["doc_id"],
            },
        )

        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=clean_tbl_code or f"schema_{ns}",
            actor=actor,
            action="DD_BULK_INFORMATION_SCHEMA_IMPORTED",
            details={
                "source_system": source_system,
                "created": len(created_items),
                "updated": len(updated_items),
                "governance_doc_id": grd["doc_id"],
            },
            snapshot_uri=snap_uri,
        ))
        db.commit()

        return {
            "source_system": source_system,
            "domain_namespace": ns,
            "client_scope": scope_val,
            "status": norm_status,
            "created_count": len(created_items),
            "updated_count": len(updated_items),
            "total_processed": len(all_imported_codes),
            "created_items": created_items,
            "updated_items": updated_items,
            "composed_table": composed_table_info,
            "governance_request_document": grd,
            "snapshot_uri": snap_uri,
        }
    finally:
        db.close()



def stage_schema_import_batch(
    raw_text: str,
    original_filename: str = "pasted_schema.txt",
    raw_bytes: Optional[bytes] = None,
    domain_namespace: str = "erp",
    source_system: str = "AdventureWorks2019",
    target_table_code: str = "",
    target_table_name: str = "",
    target_domain: str = "ERP_INGESTION",
    client_scope: str = "GLOBAL_CORE",
    corporate_benefit_category: str = "CUSTOMER_SUCCESS",
    actor: str = PRINCIPAL_ADMIN_IDENTITY,
) -> Dict[str, Any]:
    """
    Step 1 of 2: Accepts the uploaded schema file as-is, vaults the raw file untouched,
    computes proposed Source -> Target governance mappings in memory, and saves a staged
    batch for Steward review without touching gf_data_items yet.
    """
    rows = parse_schema_rows_from_text(raw_text)
    if not rows:
        raise ValueError("No valid schema rows found in the uploaded file.")

    ns = _normalize_sql_identifier(domain_namespace) or "erp"
    scope_val = (client_scope or "GLOBAL_CORE").strip().upper()
    batch_id = f"SCH-{datetime.now(timezone.utc).strftime('%Y')}-{uuid.uuid4().hex[:6].upper()}"

    payload_bytes = raw_bytes if raw_bytes is not None else raw_text.encode("utf-8")
    raw_sha256 = hashlib.sha256(payload_bytes).hexdigest()
    safe_fname = Path(original_filename or "schema_upload.csv").name
    raw_uri = upload_raw_document(
        "asset-snapshots",
        f"raw-schemas/{batch_id}_{safe_fname}",
        payload_bytes,
        content_type="text/csv",
    )

    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        existing_items = {i.code: i for i in db.execute(select(DataItem)).scalars().all()}
        seen_in_batch: set = set()
        staged_mappings: List[Dict[str, Any]] = []

        for idx, raw_row in enumerate(rows, start=1):
            col_name = str(raw_row.get("COLUMN_NAME") or raw_row.get("column_name") or "").strip()
            if not col_name:
                continue
            snake_col = _normalize_sql_identifier(col_name)
            target_code = f"{ns}.{snake_col}"
            is_dup_in_batch = target_code in seen_in_batch
            seen_in_batch.add(target_code)

            mapped = _map_sql_type_and_governance(raw_row)
            exists_in_dd = target_code in existing_items
            action_tag = "SKIP_DUPLICATE_COL" if is_dup_in_batch else ("UPDATE_EXISTING" if exists_in_dd else "CREATE_NEW")

            staged_mappings.append({
                "row_num": idx,
                "include": not is_dup_in_batch,
                "action_tag": action_tag,
                "source": {
                    "column_name": col_name,
                    "is_nullable": str(raw_row.get("IS_NULLABLE") or raw_row.get("is_nullable") or "YES").strip(),
                    "data_type": str(raw_row.get("DATA_TYPE") or raw_row.get("data_type") or "").strip(),
                    "character_maximum_length": raw_row.get("CHARACTER_MAXIMUM_LENGTH") or raw_row.get("character_maximum_length"),
                    "character_octet_length": raw_row.get("CHARACTER_OCTET_LENGTH") or raw_row.get("character_octet_length"),
                    "numeric_precision": raw_row.get("NUMERIC_PRECISION") or raw_row.get("numeric_precision"),
                    "numeric_precision_radix": raw_row.get("NUMERIC_PRECISION_RADIX") or raw_row.get("numeric_precision_radix"),
                    "numeric_scale": raw_row.get("NUMERIC_SCALE") or raw_row.get("numeric_scale"),
                    "datetime_precision": raw_row.get("DATETIME_PRECISION") or raw_row.get("datetime_precision"),
                },
                "target": {
                    "code": target_code,
                    "label": _humanize_heading(col_name),
                    "data_type": mapped["canonical_type"],
                    "classification": mapped["classification"],
                    "policy_id": mapped["policy_id"],
                    "security_id": mapped["security_id"],
                    "masking_override": "INHERIT_SECURITY_ID",
                    "client_scope": scope_val,
                    "validation_rule": mapped["validation_rule"],
                    "description": (
                        f"Imported from {source_system} [{col_name}] • SQL Type: {mapped['validation_rule'].get('source_sql_type')} "
                        f"• Nullable: {'YES' if mapped['nullable'] else 'NO'}"
                    ),
                },
            })

        if not staged_mappings:
            raise ValueError("No valid COLUMN_NAME entries found in uploaded schema.")

        grd = _upsert_governance_request_document(
            db=db,
            request_type="STAGED_SCHEMA_STEWARD_REVIEW",
            target_entity_id=batch_id,
            target_entity_label=f"{source_system} ({safe_fname} • {len(staged_mappings)} source rows)",
            requested_by=actor,
            corporate_benefit_category=corporate_benefit_category,
            expected_kpi_impact=f"Steward review of {len(staged_mappings)} source schema columns for {ns}.*",
            business_justification=f"Raw schema '{safe_fname}' uploaded as-is (SHA256: {raw_sha256[:12]}...) and staged for Source -> Target Steward approval.",
            decision_status="PENDING_APPROVAL",
        )

        batch = SchemaImportBatch(
            batch_id=batch_id,
            source_system=source_system.strip() or "External_SQL_Source",
            original_filename=safe_fname,
            raw_file_uri=raw_uri,
            raw_file_sha256=raw_sha256,
            domain_namespace=ns,
            target_table_code=target_table_code.strip(),
            target_table_name=target_table_name.strip(),
            target_domain=(target_domain or "ERP_INGESTION").strip().upper(),
            client_scope=scope_val,
            corporate_benefit_category=corporate_benefit_category,
            staged_mappings=staged_mappings,
            status="STAGED_PENDING_STEWARD",
            governance_doc_id=grd["doc_id"],
            uploaded_by=actor,
        )
        db.add(batch)
        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=batch_id,
            actor=actor,
            action="SCHEMA_FILE_STAGED_FOR_STEWARD_REVIEW",
            details={"filename": safe_fname, "row_count": len(staged_mappings), "raw_sha256": raw_sha256, "governance_doc_id": grd["doc_id"]},
            snapshot_uri=raw_uri,
        ))
        db.commit()

        return {
            "batch_id": batch_id,
            "status": batch.status,
            "steward_review_url": f"/dictionary/steward/{batch_id}",
            "source_system": batch.source_system,
            "original_filename": safe_fname,
            "raw_file_uri": raw_uri,
            "raw_file_sha256": raw_sha256,
            "total_source_rows": len(staged_mappings),
            "included_default_count": sum(1 for m in staged_mappings if m["include"]),
            "governance_request_document": grd,
        }
    finally:
        db.close()



def _merge_source_mapping_lineage(
    existing_list: Optional[List[Dict[str, Any]]],
    source_system: str,
    source_column_name: str,
    source_data_type: str,
    batch_id: str = "",
) -> List[Dict[str, Any]]:
    """Maintains a deduplicated multi-source lineage list for DW, Data Integration, Data Science & Semantic Layer consumers."""
    lineage = list(existing_list or [])
    if not source_column_name:
        return lineage
    sys_clean = (source_system or "External_Source").strip()
    col_clean = source_column_name.strip()
    type_clean = (source_data_type or "").strip()
    now_iso = datetime.now(timezone.utc).isoformat()

    for entry in lineage:
        if entry.get("source_system") == sys_clean and entry.get("source_column_name") == col_clean:
            entry["source_data_type"] = type_clean or entry.get("source_data_type", "")
            entry["batch_id"] = batch_id or entry.get("batch_id", "")
            entry["approved_at"] = now_iso
            return lineage

    lineage.append({
        "source_system": sys_clean,
        "source_column_name": col_clean,
        "source_data_type": type_clean,
        "batch_id": batch_id,
        "approved_at": now_iso,
    })
    return lineage


def approve_and_commit_schema_batch(
    batch_id: str,
    reviewed_mappings: Optional[List[Dict[str, Any]]] = None,
    target_table_code: Optional[str] = None,
    target_table_name: Optional[str] = None,
    corporate_benefit_category: Optional[str] = None,
    approval_reason: str = "",
    steward: str = PRINCIPAL_ADMIN_IDENTITY,
) -> Dict[str, Any]:
    """
    Step 2 of 2 (Approve): Commits the Steward-reviewed Source -> Target mappings into
    gf_data_items (as APPROVED), optionally creates/updates the target ComposedTable,
    and updates the GovernanceRequestDocument to APPROVED.
    """
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        batch = db.execute(select(SchemaImportBatch).where(SchemaImportBatch.batch_id == batch_id.strip())).scalar_one_or_none()
        if not batch:
            raise ValueError(f"Staged batch '{batch_id}' not found.")
        if batch.status == "APPROVED_COMMITTED":
            raise ValueError(f"Batch '{batch_id}' has already been approved and committed.")

        mappings = reviewed_mappings if reviewed_mappings is not None else list(batch.staged_mappings or [])
        created_count = 0
        updated_count = 0
        skipped_count = 0
        committed_codes: List[str] = []
        batch_seen: Dict[str, DataItem] = {}

        for entry in mappings:
            if not entry.get("include", True):
                skipped_count += 1
                continue
            tgt = entry.get("target") or {}
            src = entry.get("source") or {}
            code = str(tgt.get("code") or "").strip().lower()
            if not code or "." not in code:
                raise ValueError(f"Policy POL-NAM-001 Violation on row {entry.get('row_num')}: target code '{code}' must use <namespace>.<column> format.")

            raw_src_col = str(src.get("column_name") or "").strip()
            raw_src_type = str(src.get("data_type") or "").strip()
            existing = batch_seen.get(code) or db.execute(select(DataItem).where(DataItem.code == code)).scalar_one_or_none()
            if existing:
                existing.label = str(tgt.get("label") or existing.label).strip()
                existing.data_type = str(tgt.get("data_type") or existing.data_type).strip()
                existing.classification = str(tgt.get("classification") or existing.classification).strip().upper()
                existing.policy_id = str(tgt.get("policy_id") or existing.policy_id).strip().upper()
                existing.security_id = str(tgt.get("security_id") or existing.security_id).strip().upper()
                existing.masking_override = str(tgt.get("masking_override") or "INHERIT_SECURITY_ID").strip().upper()
                existing.client_scope = str(tgt.get("client_scope") or batch.client_scope).strip().upper()
                if raw_src_col:
                    existing.source_system = batch.source_system
                    existing.source_column_name = raw_src_col
                    existing.source_data_type = raw_src_type
                    existing.source_mappings = _merge_source_mapping_lineage(
                        existing.source_mappings, batch.source_system, raw_src_col, raw_src_type, batch.batch_id
                    )
                existing.status = "APPROVED"
                if tgt.get("validation_rule"):
                    existing.validation_rule = tgt["validation_rule"]
                if tgt.get("description"):
                    existing.description = tgt["description"]
                updated_count += 1
            else:
                initial_lineage = _merge_source_mapping_lineage(
                    [], batch.source_system, raw_src_col, raw_src_type, batch.batch_id
                )
                new_item = DataItem(
                    id=f"di_{uuid.uuid4().hex[:12]}",
                    code=code,
                    label=str(tgt.get("label") or _humanize_heading(raw_src_col or code)).strip(),
                    data_type=str(tgt.get("data_type") or "string").strip(),
                    classification=str(tgt.get("classification") or "COMMERCIAL_RESTRICTED").strip().upper(),
                    policy_id=str(tgt.get("policy_id") or "POL-NAM-001").strip().upper(),
                    security_id=str(tgt.get("security_id") or "SEC-COM-10").strip().upper(),
                    masking_override=str(tgt.get("masking_override") or "INHERIT_SECURITY_ID").strip().upper(),
                    client_scope=str(tgt.get("client_scope") or batch.client_scope).strip().upper(),
                    source_system=batch.source_system if raw_src_col else "CDS_CANONICAL",
                    source_column_name=raw_src_col,
                    source_data_type=raw_src_type,
                    source_mappings=initial_lineage,
                    status="APPROVED",
                    validation_rule=tgt.get("validation_rule") or {},
                    description=str(tgt.get("description") or f"Approved from {batch.source_system} [{raw_src_col}] ({batch.batch_id})").strip(),
                )
                db.add(new_item)
                batch_seen[code] = new_item
                created_count += 1

            target_obj = existing if existing else new_item
            _sync_fundamental_element_for_item(db, target_obj)
            if code not in committed_codes:
                committed_codes.append(code)

        if not committed_codes:
            raise ValueError("At least one column must be included/checked before approving the batch.")

        eff_tbl_code_raw = target_table_code if target_table_code is not None else batch.target_table_code
        eff_tbl_name = target_table_name if target_table_name is not None else batch.target_table_name
        composed_table_info = None
        if eff_tbl_code_raw and eff_tbl_code_raw.strip():
            clean_tbl_code = _normalize_sql_identifier(eff_tbl_code_raw)
            if not clean_tbl_code.startswith("tbl_"):
                clean_tbl_code = f"tbl_{clean_tbl_code}"
            tbl = db.execute(select(ComposedTable).where(ComposedTable.code == clean_tbl_code)).scalar_one_or_none()
            if tbl:
                merged = list(tbl.item_codes or [])
                for c in committed_codes:
                    if c not in merged:
                        merged.append(c)
                tbl.item_codes = merged
                tbl.status = "APPROVED"
            else:
                tbl = ComposedTable(
                    id=f"ct_{uuid.uuid4().hex[:12]}",
                    code=clean_tbl_code,
                    name=(eff_tbl_name or "").strip() or _humanize_heading(clean_tbl_code.replace("tbl_", "")),
                    domain=batch.target_domain or "ERP_INGESTION",
                    item_codes=committed_codes,
                    governance_tier=20,
                    policy_id="POL-NAM-001",
                    security_id="SEC-COM-10",
                    status="APPROVED",
                    description=f"Steward-approved schema from {batch.source_system} (Batch {batch.batch_id}).",
                )
                db.add(tbl)
            composed_table_info = {"code": tbl.code, "name": tbl.name, "column_count": len(tbl.item_codes)}

        eff_benefit = corporate_benefit_category or batch.corporate_benefit_category or "CUSTOMER_SUCCESS"
        reason_text = approval_reason.strip() or f"Steward approved {len(committed_codes)} Source -> Target mappings ({created_count} new, {updated_count} updated, {skipped_count} skipped)."

        grd = _upsert_governance_request_document(
            db=db,
            request_type="STAGED_SCHEMA_STEWARD_REVIEW",
            target_entity_id=batch.batch_id,
            target_entity_label=f"{batch.source_system} ({batch.original_filename})",
            requested_by=batch.uploaded_by,
            corporate_benefit_category=eff_benefit,
            decision_status="APPROVED",
            decision_reason=reason_text,
            decided_by=steward,
        )

        batch.staged_mappings = mappings
        batch.status = "APPROVED_COMMITTED"
        batch.steward_notes = reason_text
        batch.reviewed_by = steward
        batch.reviewed_at = datetime.now(timezone.utc)

        snap_uri = upload_snapshot_blob(
            "asset-snapshots",
            f"schema-imports/{batch.batch_id}_approved.json",
            {
                "batch_id": batch.batch_id,
                "status": "APPROVED_COMMITTED",
                "created_count": created_count,
                "updated_count": updated_count,
                "skipped_count": skipped_count,
                "composed_table": composed_table_info,
                "governance_doc_id": grd["doc_id"],
                "approved_by": steward,
            },
        )

        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=batch.batch_id,
            actor=steward,
            action="SCHEMA_BATCH_APPROVED_AND_COMMITTED",
            details={"created": created_count, "updated": updated_count, "skipped": skipped_count, "governance_doc_id": grd["doc_id"]},
            snapshot_uri=snap_uri,
        ))
        db.commit()

        return {
            "batch_id": batch.batch_id,
            "status": batch.status,
            "created_count": created_count,
            "updated_count": updated_count,
            "skipped_count": skipped_count,
            "composed_table": composed_table_info,
            "governance_request_document": grd,
            "snapshot_uri": snap_uri,
        }
    finally:
        db.close()


def reject_schema_batch(
    batch_id: str,
    rejection_reason: str,
    steward: str = PRINCIPAL_ADMIN_IDENTITY,
) -> Dict[str, Any]:
    if not rejection_reason or not rejection_reason.strip():
        raise ValueError("Please provide a rejection reason for the Governance Request Document.")
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        batch = db.execute(select(SchemaImportBatch).where(SchemaImportBatch.batch_id == batch_id.strip())).scalar_one_or_none()
        if not batch:
            raise ValueError(f"Staged batch '{batch_id}' not found.")
        batch.status = "REJECTED"
        batch.steward_notes = rejection_reason.strip()
        batch.reviewed_by = steward
        batch.reviewed_at = datetime.now(timezone.utc)

        grd = _upsert_governance_request_document(
            db=db,
            request_type="STAGED_SCHEMA_STEWARD_REVIEW",
            target_entity_id=batch.batch_id,
            target_entity_label=f"{batch.source_system} ({batch.original_filename})",
            requested_by=batch.uploaded_by,
            corporate_benefit_category="COMPLIANCE_IP_SHIELD",
            decision_status="REJECTED",
            decision_reason=rejection_reason.strip(),
            decided_by=steward,
        )
        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=batch.batch_id,
            actor=steward,
            action="SCHEMA_BATCH_REJECTED",
            details={"reason": rejection_reason.strip(), "governance_doc_id": grd["doc_id"]},
            snapshot_uri=grd["document_uri"],
        ))
        db.commit()
        return {"batch_id": batch.batch_id, "status": batch.status, "governance_request_document": grd}
    finally:
        db.close()



def recruit_downline_partner(
    sponsor_attribution_id: str,
    recruit_persona_type: str,
    candidate_name: str,
    candidate_email: str,
    organization_name: str = "",
    jurisdiction: str = "US-FL",
    territory_focus: str = "",
    recruitment_notes: str = "",
) -> Dict[str, Any]:
    """
    Allows an active Stage 4 PARTNER_INDEPENDENT_TEAM (with entitlements.team_building_enabled=True)
    to recursively recruit another PARTNER_INDEPENDENT_TEAM or PARTNER_ASSOCIATE into their downline,
    automatically binding parent_partner_code = sponsor_attribution_id and sealing a GovernanceRequestDocument.
    """
    sponsor_code = (sponsor_attribution_id or "").strip().upper()
    if not sponsor_code:
        raise ValueError("Sponsoring Partner Attribution ID (e.g., CDS-TEAM-XXXXXX) is required.")

    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        if sponsor_code == "CDS-PRINCIPAL-ROOT":
            inv_res = create_partner_invitation(
                persona_type=PERSONA_ALIASES.get(recruit_persona_type.upper().strip(), recruit_persona_type.upper().strip()),
                candidate_name=candidate_name,
                candidate_email=candidate_email,
                organization_name=organization_name,
                jurisdiction=jurisdiction,
                territory_focus=territory_focus,
                parent_partner_code="CDS-PRINCIPAL-ROOT",
                interview_notes=recruitment_notes or f"Issued directly by Principal Root ({PRINCIPAL_ADMIN_IDENTITY})",
                issued_by=PRINCIPAL_ADMIN_IDENTITY,
            )
            grd = _upsert_governance_request_document(
                db=db,
                request_type="RECURSIVE_PARTNER_DOWNLINE_RECRUIT",
                target_entity_id=inv_res["token"],
                target_entity_label=f"{candidate_name} -> {inv_res['persona_type']} (Principal Root)",
                requested_by=PRINCIPAL_ADMIN_IDENTITY,
                corporate_benefit_category="SALES_VELOCITY",
                decision_status="APPROVED",
                decision_reason="Issued by Principal Root Authority (pierre@ClearDataSolutionsinc.net).",
                decided_by=PRINCIPAL_ADMIN_IDENTITY,
            )
            db.commit()
            return {
                "sponsor_attribution_id": "CDS-PRINCIPAL-ROOT",
                "sponsor_name": f"Pierre Godard ({PRINCIPAL_ADMIN_IDENTITY})",
                "governance_request_document": grd,
                **inv_res,
            }

        sponsor_wf = db.execute(
            select(OnboardingWorkflow).where(OnboardingWorkflow.attribution_id == sponsor_code)
        ).scalar_one_or_none()
        if not sponsor_wf:
            raise ValueError(f"Sponsoring Partner Attribution ID '{sponsor_code}' not found.")
        if sponsor_wf.stage != "STAGE_4_PROVISIONED_ACTIVE":
            raise ValueError(
                f"Sponsor '{sponsor_code}' is currently in stage '{sponsor_wf.stage}'. "
                "Downline recruiting unlocks only after Stage 4 provisioning is active."
            )

        sponsor_bundle = _resolve_bundle(db, sponsor_wf.persona_type, require_approved=False)
        if not (sponsor_bundle.entitlements or {}).get("team_building_enabled"):
            raise ValueError(
                f"Partner track '{sponsor_wf.persona_type}' does not include team_building_enabled authority. "
                "Only PARTNER_INDEPENDENT_TEAM sponsors may recruit downline Partner-Teams or Associates."
            )

        normalized_recruit = PERSONA_ALIASES.get(recruit_persona_type.upper().strip(), recruit_persona_type.upper().strip())
        if normalized_recruit not in ("PARTNER_INDEPENDENT_TEAM", "PARTNER_ASSOCIATE"):
            raise ValueError(
                "Downline recruitment supports 'PARTNER_INDEPENDENT_TEAM' (sub-team lead) or 'PARTNER_ASSOCIATE' (outbound/referral rep)."
            )

        inv_res = create_partner_invitation(
            persona_type=normalized_recruit,
            candidate_name=candidate_name,
            candidate_email=candidate_email,
            organization_name=organization_name,
            jurisdiction=jurisdiction,
            territory_focus=territory_focus,
            parent_partner_code=sponsor_code,
            interview_notes=recruitment_notes or f"Recruited into downline by Sponsor {sponsor_wf.candidate_name} ({sponsor_code})",
            issued_by=f"{sponsor_wf.candidate_email} ({sponsor_code})",
        )

        grd = _upsert_governance_request_document(
            db=db,
            request_type="RECURSIVE_PARTNER_DOWNLINE_RECRUIT",
            target_entity_id=inv_res["token"],
            target_entity_label=f"{candidate_name} -> {normalized_recruit} (Sponsor: {sponsor_code})",
            requested_by=sponsor_wf.candidate_email,
            corporate_benefit_category="SALES_VELOCITY",
            expected_kpi_impact=f"Multi-tier channel expansion under {sponsor_code} ({jurisdiction})",
            business_justification=recruitment_notes or f"Sponsor {sponsor_wf.candidate_name} ({sponsor_code}) issued downline team invitation.",
            decision_status="APPROVED",
            decision_reason="Authorized under POL-SOL-003 & Sponsor team_building_enabled entitlement.",
            decided_by=PRINCIPAL_ADMIN_IDENTITY,
        )

        db.add(AuditLedger(
            id=f"aud_{uuid.uuid4().hex[:12]}",
            workflow_id=sponsor_wf.id,
            actor=sponsor_wf.candidate_email,
            action="RECURSIVE_DOWNLINE_PARTNER_INVITED",
            details={
                "sponsor_attribution_id": sponsor_code,
                "recruit_token": inv_res["token"],
                "recruit_persona_type": normalized_recruit,
                "recruit_email": candidate_email,
                "governance_doc_id": grd["doc_id"],
            },
            snapshot_uri=inv_res.get("snapshot_uri", ""),
        ))
        db.commit()

        return {
            "sponsor_attribution_id": sponsor_code,
            "sponsor_name": sponsor_wf.candidate_name,
            "governance_request_document": grd,
            **inv_res,
        }
    finally:
        db.close()


def get_partner_downline_tree(attribution_id: str) -> Dict[str, Any]:
    """
    Resolves the complete recursive upline chain and multi-tier downline tree (Depth 1, Depth 2, Depth 3...)
    for any Partner Attribution ID from gf_onboarding_workflows and gf_partner_invitations.
    """
    code = (attribution_id or "").strip().upper()
    _, SessionLocal = get_engine_and_session()
    db = SessionLocal()
    try:
        all_wfs = db.execute(select(OnboardingWorkflow)).scalars().all()
        all_invs = db.execute(select(PartnerInvitation)).scalars().all()

        wf_by_attr = {w.attribution_id.upper(): w for w in all_wfs if w.attribution_id}
        if code == "CDS-PRINCIPAL-ROOT":
            # Build top-level tree of all direct Principal-sponsored partners (no parent_partner_code or parent == CDS-PRINCIPAL-ROOT)
            top_wfs = [
                w for w in all_wfs
                if not ((w.intake_payload or {}).get("parent_partner_code") or "").strip()
                or ((w.intake_payload or {}).get("parent_partner_code") or "").strip().upper() == "CDS-PRINCIPAL-ROOT"
            ]
            children_wfs_map: Dict[str, List[OnboardingWorkflow]] = {}
            for w in all_wfs:
                p_code = ((w.intake_payload or {}).get("parent_partner_code") or "").strip().upper()
                if p_code and p_code != "CDS-PRINCIPAL-ROOT":
                    children_wfs_map.setdefault(p_code, []).append(w)
            pending_invs_map: Dict[str, List[PartnerInvitation]] = {}
            for inv in all_invs:
                p_code = (inv.parent_partner_code or "").strip().upper()
                if p_code and not inv.workflow_id:
                    pending_invs_map.setdefault(p_code, []).append(inv)

            def _build_principal_sub(parent_c: str, depth: int, seen: set) -> List[Dict[str, Any]]:
                out_n: List[Dict[str, Any]] = []
                for cw in children_wfs_map.get(parent_c, []):
                    ca = (cw.attribution_id or "").upper()
                    if ca in seen:
                        continue
                    p = cw.intake_payload or {}
                    out_n.append({
                        "tier_depth": depth,
                        "node_type": "WORKFLOW",
                        "attribution_id": cw.attribution_id,
                        "workflow_id": cw.id,
                        "candidate_name": cw.candidate_name,
                        "organization_name": p.get("organization_name", ""),
                        "candidate_email": cw.candidate_email,
                        "persona_type": cw.persona_type,
                        "jurisdiction": cw.jurisdiction,
                        "stage": cw.stage,
                        "granted_rbac_tier": cw.granted_rbac_tier,
                        "can_recruit_subteams": cw.persona_type == "PARTNER_INDEPENDENT_TEAM" and cw.stage == "STAGE_4_PROVISIONED_ACTIVE",
                        "children": _build_principal_sub(ca, depth + 1, seen | {ca}),
                    })
                for pinv in pending_invs_map.get(parent_c, []):
                    out_n.append({
                        "tier_depth": depth,
                        "node_type": "INVITATION_PENDING_DOCS",
                        "token": pinv.token,
                        "invite_url": f"/onboard?invite={pinv.token}",
                        "candidate_name": pinv.candidate_name,
                        "organization_name": pinv.organization_name,
                        "candidate_email": pinv.candidate_email,
                        "persona_type": pinv.persona_type,
                        "jurisdiction": pinv.jurisdiction,
                        "stage": pinv.status,
                        "children": [],
                    })
                return out_n

            root_nodes: List[Dict[str, Any]] = []
            for tw in top_wfs:
                ta = (tw.attribution_id or "").upper()
                p = tw.intake_payload or {}
                root_nodes.append({
                    "tier_depth": 1,
                    "node_type": "WORKFLOW",
                    "attribution_id": tw.attribution_id,
                    "workflow_id": tw.id,
                    "candidate_name": tw.candidate_name,
                    "organization_name": p.get("organization_name", ""),
                    "candidate_email": tw.candidate_email,
                    "persona_type": tw.persona_type,
                    "jurisdiction": tw.jurisdiction,
                    "stage": tw.stage,
                    "granted_rbac_tier": tw.granted_rbac_tier,
                    "can_recruit_subteams": tw.persona_type == "PARTNER_INDEPENDENT_TEAM" and tw.stage == "STAGE_4_PROVISIONED_ACTIVE",
                    "children": _build_principal_sub(ta, 2, {ta}),
                })
            for pinv in pending_invs_map.get("CDS-PRINCIPAL-ROOT", []):
                root_nodes.append({
                    "tier_depth": 1,
                    "node_type": "INVITATION_PENDING_DOCS",
                    "token": pinv.token,
                    "invite_url": f"/onboard?invite={pinv.token}",
                    "candidate_name": pinv.candidate_name,
                    "organization_name": pinv.organization_name,
                    "candidate_email": pinv.candidate_email,
                    "persona_type": pinv.persona_type,
                    "jurisdiction": pinv.jurisdiction,
                    "stage": pinv.status,
                    "children": [],
                })

            def _cnt(lst: List[Dict[str, Any]]) -> int:
                return sum(1 + _cnt(x.get("children") or []) for x in lst)

            return {
                "attribution_id": "CDS-PRINCIPAL-ROOT",
                "workflow_id": "PRINCIPAL_ROOT",
                "candidate_name": f"Pierre Godard ({PRINCIPAL_ADMIN_IDENTITY})",
                "organization_name": "Clear Data Solutions Inc.",
                "persona_type": "PRINCIPAL_ADMIN_PARITY",
                "stage": "STAGE_4_PROVISIONED_ACTIVE",
                "team_building_enabled": True,
                "referral_cta_url": "/partners/apply?ref=CDS-PRINCIPAL-ROOT",
                "upline_chain": [],
                "total_downline_nodes": _cnt(root_nodes),
                "downline_tree": root_nodes,
            }

        root_wf = wf_by_attr.get(code)
        if not root_wf:
            raise ValueError(f"Partner Attribution ID '{code}' not found.")

        bundle = _resolve_bundle(db, root_wf.persona_type, require_approved=False)

        # Build Upline Chain (Root -> Parent -> Grandparent...)
        upline: List[Dict[str, Any]] = []
        visited_up = {code}
        curr_parent = ((root_wf.intake_payload or {}).get("parent_partner_code") or "").strip().upper()
        while curr_parent and curr_parent not in visited_up:
            visited_up.add(curr_parent)
            p_wf = wf_by_attr.get(curr_parent)
            if not p_wf:
                upline.append({"attribution_id": curr_parent, "candidate_name": "External / Unlinked Sponsor", "stage": "UNKNOWN"})
                break
            upline.append({
                "attribution_id": p_wf.attribution_id,
                "candidate_name": p_wf.candidate_name,
                "persona_type": p_wf.persona_type,
                "stage": p_wf.stage,
            })
            curr_parent = ((p_wf.intake_payload or {}).get("parent_partner_code") or "").strip().upper()

        # Index children by parent_partner_code
        children_wfs_map: Dict[str, List[OnboardingWorkflow]] = {}
        for w in all_wfs:
            p_code = ((w.intake_payload or {}).get("parent_partner_code") or "").strip().upper()
            if p_code:
                children_wfs_map.setdefault(p_code, []).append(w)

        pending_invs_map: Dict[str, List[PartnerInvitation]] = {}
        for inv in all_invs:
            p_code = (inv.parent_partner_code or "").strip().upper()
            if p_code and not inv.workflow_id:
                pending_invs_map.setdefault(p_code, []).append(inv)

        def _build_subtree(parent_code: str, depth: int, seen: set) -> List[Dict[str, Any]]:
            nodes: List[Dict[str, Any]] = []
            for cw in children_wfs_map.get(parent_code, []):
                c_attr = (cw.attribution_id or "").upper()
                if c_attr in seen:
                    continue
                next_seen = seen | {c_attr}
                p = cw.intake_payload or {}
                nodes.append({
                    "tier_depth": depth,
                    "node_type": "WORKFLOW",
                    "attribution_id": cw.attribution_id,
                    "workflow_id": cw.id,
                    "candidate_name": cw.candidate_name,
                    "organization_name": p.get("organization_name", ""),
                    "candidate_email": cw.candidate_email,
                    "persona_type": cw.persona_type,
                    "jurisdiction": cw.jurisdiction,
                    "stage": cw.stage,
                    "granted_rbac_tier": cw.granted_rbac_tier,
                    "can_recruit_subteams": cw.persona_type == "PARTNER_INDEPENDENT_TEAM" and cw.stage == "STAGE_4_PROVISIONED_ACTIVE",
                    "children": _build_subtree(c_attr, depth + 1, next_seen),
                })
            for pinv in pending_invs_map.get(parent_code, []):
                nodes.append({
                    "tier_depth": depth,
                    "node_type": "INVITATION_PENDING_DOCS",
                    "token": pinv.token,
                    "invite_url": f"/onboard?invite={pinv.token}",
                    "candidate_name": pinv.candidate_name,
                    "organization_name": pinv.organization_name,
                    "candidate_email": pinv.candidate_email,
                    "persona_type": pinv.persona_type,
                    "jurisdiction": pinv.jurisdiction,
                    "stage": pinv.status,
                    "children": [],
                })
            return nodes

        downline_tree = _build_subtree(code, 1, {code})

        def _count_nodes(tree_list: List[Dict[str, Any]]) -> int:
            total = 0
            for n in tree_list:
                total += 1 + _count_nodes(n.get("children") or [])
            return total

        return {
            "attribution_id": root_wf.attribution_id,
            "workflow_id": root_wf.id,
            "candidate_name": root_wf.candidate_name,
            "organization_name": (root_wf.intake_payload or {}).get("organization_name", ""),
            "persona_type": root_wf.persona_type,
            "stage": root_wf.stage,
            "team_building_enabled": bool((bundle.entitlements or {}).get("team_building_enabled", False)) and root_wf.stage == "STAGE_4_PROVISIONED_ACTIVE",
            "referral_cta_url": f"/partners/apply?ref={root_wf.attribution_id}",
            "upline_chain": upline,
            "total_downline_nodes": _count_nodes(downline_tree),
            "downline_tree": downline_tree,
        }
    finally:
        db.close()


if __name__ == "__main__":
    if "--init-and-seed" in sys.argv:
        result = init_and_seed()
        print(json.dumps(result, indent=2))
