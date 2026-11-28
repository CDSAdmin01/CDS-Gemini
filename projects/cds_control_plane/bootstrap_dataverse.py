import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import yaml
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
for extra_path in (HERE, HERE.parent / "cds_bootstrapper"):
    if extra_path.is_dir() and str(extra_path) not in sys.path:
        sys.path.insert(0, str(extra_path))

from dataverse_client import DataverseWebApiClient
from steps import (
    ensure_custom_tables,
    ensure_extended_standard_tables,
    ensure_publisher_and_solution,
    ensure_relationships,
)

logger = logging.getLogger("cds.bootstrap")


def configure_logging(log_file: str) -> None:
    handlers: List[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, mode="w", encoding="utf-8"))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        handlers=handlers,
        force=True,
    )


def resolve_default_manifest_dir() -> Path:
    candidates = [
        HERE.parent / "account extensions" / "manifests",
        HERE / "manifests",
        HERE.parent / "manifests",
    ]
    for c in candidates:
        if c.is_dir():
            return c
    return candidates[0]


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap CDS Dataverse Schema via Web API v9.2")
    parser.add_argument("--manifest", nargs="+", default=None, help="Explicit YAML schema manifest files.")
    parser.add_argument("--manifest-dir", default=None, help="Directory of numbered YAML manifests.")
    parser.add_argument("--log-file", default="bootstrap_output.log", help="Output log file path.")
    parser.add_argument("--dry-run", action="store_true", help="Validate YAML and payloads locally.")
    parser.add_argument("--skip-publish", action="store_true", help="Skip PublishAllXml at the end.")
    args = parser.parse_args()

    configure_logging(args.log_file)
    load_dotenv()

    if args.manifest:
        manifest_paths = [Path(p) for p in args.manifest]
    else:
        manifest_dir = Path(args.manifest_dir) if args.manifest_dir else resolve_default_manifest_dir()
        if not manifest_dir.is_dir():
            logger.error("Manifest directory not found: %s", manifest_dir)
            sys.exit(1)
        manifest_paths = sorted(manifest_dir.glob("*.yaml"))

    if not manifest_paths:
        logger.error("No YAML manifest files found to process.")
        sys.exit(1)

    loaded_manifests: List[tuple[Path, Dict[str, Any]]] = []
    for path in manifest_paths:
        if not path.exists():
            logger.error("Manifest not found: %s", path)
            sys.exit(1)
        raw_yaml = path.read_text(encoding="utf-8-sig").replace("\t", "  ")
        loaded_manifests.append((path, yaml.safe_load(raw_yaml)))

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
        logger.info("=== Applying manifest: %s ===", path.name)
        ensure_publisher_and_solution(client, manifest, dry_run=args.dry_run)
        ensure_extended_standard_tables(client, manifest, dry_run=args.dry_run)
        ensure_custom_tables(client, manifest, dry_run=args.dry_run)
        ensure_relationships(client, manifest, dry_run=args.dry_run)

    if not args.dry_run and not args.skip_publish:
        client.publish_all()
        logger.info("Bootstrap complete! Log written to %s", args.log_file)
    else:
        logger.info("Run complete. Log written to %s", args.log_file)


if __name__ == "__main__":
    main()
