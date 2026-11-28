import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import yaml
from dotenv import load_dotenv

from dataverse_client import DataverseWebApiClient
from metadata_builders import (
    build_attribute_payload,
    build_entity_payload,
    build_one_to_many_relationship_payload,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("cds.bootstrap")


def ensure_publisher_and_solution(client: DataverseWebApiClient, manifest: Dict[str, Any], dry_run: bool) -> None:
    pub = manifest["publisher"]
    sol = manifest["solution"]

    if dry_run:
        logger.info("[DRY-RUN] Publisher '%s' (prefix: %s_) -> OK", pub["unique_name"], pub["prefix"])
        logger.info("[DRY-RUN] Solution '%s' -> OK", sol["unique_name"])
        return

    resp = client.request(
        "GET",
        f"publishers?$filter=uniquename eq '{pub['unique_name']}'&$select=publisherid,uniquename",
        include_solution=False,
    )
    resp.raise_for_status()
    records = resp.json().get("value", [])

    if records:
        publisher_id = records[0]["publisherid"]
        logger.info("Publisher '%s' already exists (%s).", pub["unique_name"], publisher_id)
    else:
        logger.info("Creating Publisher '%s' (prefix: %s_)...", pub["unique_name"], pub["prefix"])
        create_pub = client.request(
            "POST",
            "publishers",
            payload={
                "uniquename": pub["unique_name"],
                "friendlyname": pub["friendly_name"],
                "customizationprefix": pub["prefix"],
                "customizationoptionvalueprefix": int(pub["option_value_prefix"]),
            },
            include_solution=False,
            extra_headers={"Prefer": "return=representation"},
        )
        if not create_pub.ok:
            raise RuntimeError(f"Failed creating publisher: {create_pub.status_code} {create_pub.text}")
        publisher_id = create_pub.json()["publisherid"]

    sol_resp = client.request(
        "GET",
        f"solutions?$filter=uniquename eq '{sol['unique_name']}'&$select=solutionid,uniquename",
        include_solution=False,
    )
    sol_resp.raise_for_status()
    if sol_resp.json().get("value"):
        logger.info("Solution '%s' already exists.", sol["unique_name"])
    else:
        logger.info("Creating Solution '%s'...", sol["unique_name"])
        create_sol = client.request(
            "POST",
            "solutions",
            payload={
                "uniquename": sol["unique_name"],
                "friendlyname": sol["friendly_name"],
                "version": sol["version"],
                "publisherid@odata.bind": f"/publishers({publisher_id})",
            },
            include_solution=False,
        )
        if not create_sol.ok:
            raise RuntimeError(f"Failed creating solution: {create_sol.status_code} {create_sol.text}")


def ensure_extended_standard_tables(client: DataverseWebApiClient, manifest: Dict[str, Any], dry_run: bool) -> None:
    for ext in manifest.get("extended_standard_tables", []):
        entity_name = ext["logical_name"]
        logger.info("Checking extensions on standard table '%s'...", entity_name)
        for attr in ext.get("attributes", []):
            attr_logical = attr["schema_name"].lower()
            payload = build_attribute_payload(attr)  # Validates payload even in dry-run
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
        entity_payload = build_entity_payload(table)  # Validates table & primary col even in dry-run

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
        payload = build_one_to_many_relationship_payload(rel)
        if dry_run:
            logger.info("[DRY-RUN CREATE REL] '%s' (%s 1:N %s) -> Payload OK", rel_schema, rel["parent_entity"], rel["child_entity"])
            continue
        if client.relationship_exists(rel_schema):
            logger.info("[SKIP REL] '%s' already exists.", rel_schema)
            continue
        logger.info("[CREATE REL] '%s' (%s 1:N %s via %s)...", rel_schema, rel["parent_entity"], rel["child_entity"], rel["lookup_schema_name"])
        resp = client.request("POST", "RelationshipDefinitions", payload=payload)
        if not resp.ok:
            raise RuntimeError(f"Failed creating relationship {rel_schema}: {resp.status_code} {resp.text}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap CDS Dataverse Schema via Web API v9.2")
    parser.add_argument(
        "--manifest",
        nargs="+",
        default=["schema_manifest.yaml"],
        help="One or more YAML schema manifest files to apply in order.",
    )
    parser.add_argument(
        "--manifest-dir",
        default=None,
        help="Optional directory of numbered YAML manifests (e.g., manifests/) to apply after --manifest.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate YAML and payloads locally without calling Dataverse.",
    )
    args = parser.parse_args()

    load_dotenv()

    manifest_paths: List[Path] = [Path(p) for p in args.manifest]
    if args.manifest_dir:
        manifest_dir = Path(args.manifest_dir)
        if not manifest_dir.is_dir():
            logger.error("Manifest directory not found: %s", manifest_dir)
            sys.exit(1)
        manifest_paths.extend(sorted(manifest_dir.glob("*.yaml")))

    loaded_manifests: List[tuple[Path, Dict[str, Any]]] = []
    for path in manifest_paths:
        if not path.exists():
            logger.error("Manifest not found: %s", path)
            sys.exit(1)
        with path.open("r", encoding="utf-8") as f:
            loaded_manifests.append((path, yaml.safe_load(f)))

    tenant_id = os.getenv("TENANT_ID", "")
    client_id = os.getenv("CLIENT_ID", "")
    client_secret = os.getenv("CLIENT_SECRET", "")
    dataverse_url = os.getenv("DATAVERSE_URL", "")
    solution_name = loaded_manifests[0][1]["solution"]["unique_name"]

    if not args.dry_run and not all([tenant_id, client_id, client_secret, dataverse_url]):
        logger.error("Missing required env vars: TENANT_ID, CLIENT_ID, CLIENT_SECRET, DATAVERSE_URL")
        sys.exit(1)

    client = DataverseWebApiClient(
        tenant_id=tenant_id or "dry-run",
        client_id=client_id or "dry-run",
        client_secret=client_secret or "dry-run",
        dataverse_url=dataverse_url or "https://dry-run.crm.dynamics.com",
        solution_unique_name=solution_name,
    )

    for path, manifest in loaded_manifests:
        logger.info("=== Applying manifest: %s ===", path)
        ensure_publisher_and_solution(client, manifest, dry_run=args.dry_run)
        ensure_extended_standard_tables(client, manifest, dry_run=args.dry_run)
        ensure_custom_tables(client, manifest, dry_run=args.dry_run)
        ensure_relationships(client, manifest, dry_run=args.dry_run)

    if not args.dry_run:
        client.publish_all()
        logger.info("Bootstrap complete! All CDS tables, columns, and relationships are live in Dataverse.")
    else:
        logger.info("Dry-run complete! All tables, attributes, and relationships validated cleanly offline.")


if __name__ == "__main__":
    main()
