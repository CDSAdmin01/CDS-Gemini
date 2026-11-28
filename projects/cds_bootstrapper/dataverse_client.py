import logging
import time
from typing import Any, Dict, Optional

import msal
import requests

logger = logging.getLogger("cds.dataverse_client")


class DataverseWebApiClient:
    def __init__(
        self,
        tenant_id: str,
        client_id: str,
        client_secret: str,
        dataverse_url: str,
        solution_unique_name: Optional[str] = None,
    ):
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.base_url = dataverse_url.rstrip("/")
        self.api_url = f"{self.base_url}/api/data/v9.2"
        self.solution_unique_name = solution_unique_name
        self._msal_app: Optional[msal.ConfidentialClientApplication] = None
        self._session = requests.Session()

    def _get_msal_app(self) -> msal.ConfidentialClientApplication:
        if self._msal_app is None:
            authority = f"https://login.microsoftonline.com/{self.tenant_id}"
            self._msal_app = msal.ConfidentialClientApplication(
                client_id=self.client_id,
                client_credential=self.client_secret,
                authority=authority,
            )
        return self._msal_app

    def _get_token(self) -> str:
        app = self._get_msal_app()
        scope = [f"{self.base_url}/.default"]
        result = app.acquire_token_silent(scope, account=None)
        if not result:
            result = app.acquire_token_for_client(scopes=scope)
        if "access_token" not in result:
            raise RuntimeError(f"MSAL authentication failed: {result.get('error_description')}")
        return result["access_token"]

    def _headers(self, include_solution: bool = True, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._get_token()}",
            "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8",
            "OData-MaxVersion": "4.0",
            "OData-Version": "4.0",
        }
        if include_solution and self.solution_unique_name:
            headers["MSCRM.SolutionUniqueName"] = self.solution_unique_name
        if extra:
            headers.update(extra)
        return headers

    def request(
        self,
        method: str,
        endpoint: str,
        payload: Optional[Dict[str, Any]] = None,
        include_solution: bool = True,
        extra_headers: Optional[Dict[str, str]] = None,
        max_retries: int = 4,
    ) -> requests.Response:
        url = endpoint if endpoint.startswith("http") else f"{self.api_url}/{endpoint.lstrip('/')}"
        for attempt in range(1, max_retries + 1):
            resp = self._session.request(
                method=method.upper(),
                url=url,
                headers=self._headers(include_solution=include_solution, extra=extra_headers),
                json=payload,
                timeout=60,
            )
            if resp.status_code in (429, 503) and attempt < max_retries:
                retry_after = int(resp.headers.get("Retry-After", 2 ** attempt))
                logger.warning("Dataverse throttled (%s). Sleeping %ss before retry...", resp.status_code, retry_after)
                time.sleep(retry_after)
                continue
            return resp
        return resp

    def entity_exists(self, logical_name: str) -> bool:
        resp = self.request("GET", f"EntityDefinitions(LogicalName='{logical_name}')?$select=LogicalName", include_solution=False)
        return resp.status_code == 200

    def attribute_exists(self, entity_logical_name: str, attr_logical_name: str) -> bool:
        resp = self.request(
            "GET",
            f"EntityDefinitions(LogicalName='{entity_logical_name}')/Attributes(LogicalName='{attr_logical_name}')?$select=LogicalName",
            include_solution=False,
        )
        return resp.status_code == 200

    def relationship_exists(self, schema_name: str) -> bool:
        resp = self.request(
            "GET",
            f"RelationshipDefinitions(SchemaName='{schema_name}')?$select=SchemaName",
            include_solution=False,
        )
        return resp.status_code == 200

    def publish_all(self) -> None:
        logger.info("Publishing all Dataverse schema customizations (PublishAllXml)...")
        resp = self.request("POST", "PublishAllXml", payload={}, include_solution=False)
        if not resp.ok:
            raise RuntimeError(f"PublishAllXml failed ({resp.status_code}): {resp.text}")
        logger.info("PublishAllXml succeeded.")
