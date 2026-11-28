import logging
from databricks.sdk import WorkspaceClient
from app.models import EnvironmentProvisionRequest

logger = logging.getLogger("cds.control_plane.provisioner")


class GovernanceProvisioner:
    def provision_databricks_catalog(self, req: EnvironmentProvisionRequest) -> dict:
        logger.info("Reconciling Unity Catalog '%s' on %s", req.uc_catalog_name, req.workspace_url)
        w = WorkspaceClient(host=str(req.workspace_url))

        existing_catalogs = {c.name for c in w.catalogs.list()}
        if req.uc_catalog_name not in existing_catalogs:
            w.catalogs.create(
                name=req.uc_catalog_name,
                comment=f"CDS Governed Catalog ({req.isolation_tier} tier)",
            )

        existing_schemas = {s.name for s in w.schemas.list(catalog_name=req.uc_catalog_name)}
        for layer in ("bronze", "silver", "gold"):
            if layer not in existing_schemas:
                w.schemas.create(
                    name=layer,
                    catalog_name=req.uc_catalog_name,
                    comment=f"CDS {layer} medallion zone",
                )

        return {"catalog": req.uc_catalog_name, "schemas": ["bronze", "silver", "gold"], "status": "Active"}
