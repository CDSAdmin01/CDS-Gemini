import logging
from typing import Any, Dict
from dataverse_client import DataverseWebApiClient
from metadata_builders import (
    build_attribute_payload,
    build_entity_payload,
    build_one_to_many_relationship_payload,
)

logger = logging.getLogger("cds.bootstrap.schema")


def ensure_extended_standard_tables(client: DataverseWebApiClient, manifest: Dict[str, Any], dry_run: bool) -> None:
    for ext in manifest.get("extended_standard_tables", []):
        entity_name = ext["logical_name"]
        logger.info("Checking extensions on standard table '%s'...", entity_name)
        for attr in ext.get("attributes", []):
            attr_logical = attr["schema_name"].lower()
            payload = build_attribute_payload(attr)
            if dry_run:
                logger.info("  [DRY-RUN CREATE] Attribute '%s.%s' (%s) -> Payload OK", entity_name, attr_logical, attr["type"])
                continue
            if client.attribute_exists(entity_name, attr_logical):
                logger.info("  [SKIP] Attribute '%s.%s' already exists.", entity_name, attr_logical)
                continue
            logger.info("  [CREATE] Attribute '%s.%s' (%s)...", entity_name, attr_logical, attr["type"])
            resp = client.request("POST", f"EntityDefinitions(LogicalName='{entity_name}')/Attributes", payload=payload)
            if not resp.ok:
                raise RuntimeError(f"Failed adding {attr_logical} to {entity_name}: {resp.status_code} {resp.text}")


def ensure_custom_tables(client: DataverseWebApiClient, manifest: Dict[str, Any], dry_run: bool) -> None:
    for table in manifest.get("custom_tables", []):
        logical_name = table["schema_name"].lower()
        entity_payload = build_entity_payload(table)

        if dry_run:
            logger.info("[DRY-RUN CREATE TABLE] '%s' -> Payload OK", logical_name)
        elif not client.entity_exists(logical_name):
            logger.info("[CREATE TABLE] '%s'...", logical_name)
            resp = client.request("POST", "EntityDefinitions", payload=entity_payload)
            if not resp.ok:
                raise RuntimeError(f"Failed creating table {logical_name}: {resp.status_code} {resp.text}")
        else:
            logger.info("[EXISTS TABLE] '%s' — checking missing attributes...", logical_name)

        for attr in table.get("attributes", []):
            if attr.get("is_primary"):
                continue
            attr_logical = attr["schema_name"].lower()
            attr_payload = build_attribute_payload(attr)
            if dry_run:
                logger.info("  [DRY-RUN CREATE ATTR] '%s.%s' (%s) -> Payload OK", logical_name, attr_logical, attr["type"])
                continue
            if client.attribute_exists(logical_name, attr_logical):
                logger.info("  [SKIP ATTR] '%s.%s'", logical_name, attr_logical)
                continue
            logger.info("  [CREATE ATTR] '%s.%s' (%s)...", logical_name, attr_logical, attr["type"])
            resp = client.request("POST", f"EntityDefinitions(LogicalName='{logical_name}')/Attributes", payload=attr_payload)
            if not resp.ok:
                raise RuntimeError(f"Failed adding {attr_logical} to {logical_name}: {resp.status_code} {resp.text}")


def ensure_relationships(client: DataverseWebApiClient, manifest: Dict[str, Any], dry_run: bool) -> None:
    for rel in manifest.get("relationships", []):
        rel_schema = rel["schema_name"]
        child_entity = rel["child_entity"].lower()
        lookup_logical = rel["lookup_schema_name"].lower()
        payload = build_one_to_many_relationship_payload(rel)
        if dry_run:
            logger.info("[DRY-RUN CREATE REL] '%s' (%s 1:N %s) -> Payload OK", rel_schema, rel["parent_entity"], child_entity)
            continue
        if client.relationship_exists(rel_schema) or client.attribute_exists(child_entity, lookup_logical):
            logger.info("[SKIP REL] '%s' (or lookup '%s.%s') already exists.", rel_schema, child_entity, lookup_logical)
            continue
        logger.info("[CREATE REL] '%s' (%s 1:N %s via %s)...", rel_schema, rel["parent_entity"], child_entity, rel["lookup_schema_name"])
        resp = client.request("POST", "RelationshipDefinitions", payload=payload)
        if not resp.ok:
            raise RuntimeError(f"Failed creating relationship {rel_schema}: {resp.status_code} {resp.text}")
