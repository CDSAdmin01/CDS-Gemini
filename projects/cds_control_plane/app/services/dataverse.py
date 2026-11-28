import logging
from typing import Any, Optional
import msal
import requests
from app.config import settings

logger = logging.getLogger("cds.control_plane.dataverse")


class DataverseService:
    def __init__(self) -> None:
        self.base_url = settings.dataverse_url.rstrip("/")
        self.api_root = f"{self.base_url}/api/data/v9.2"
        self._app: Optional[msal.ConfidentialClientApplication] = None
        self._session = requests.Session()

    def _get_token(self) -> str:
        if self._app is None:
            authority = f"https://login.microsoftonline.com/{settings.tenant_id}"
            self._app = msal.ConfidentialClientApplication(
                client_id=settings.client_id,
                client_credential=settings.client_secret,
                authority=authority,
            )
        scope = [f"{self.base_url}/.default"]
        result = self._app.acquire_token_silent(scope, account=None)
        if not result:
            result = self._app.acquire_token_for_client(scopes=scope)
        if "access_token" not in result:
            raise RuntimeError(f"MSAL token error: {result.get('error_description')}")
        return result["access_token"]

    def _headers(self, prefer_representation: bool = True) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._get_token()}",
            "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8",
            "OData-MaxVersion": "4.0",
            "OData-Version": "4.0",
        }
        if prefer_representation:
            headers["Prefer"] = "return=representation"
        return headers

    def request(
        self,
        method: str,
        path: str,
        json_body: Optional[dict[str, Any]] = None,
        prefer_representation: bool = True,
    ) -> requests.Response:
        url = f"{self.api_root}/{path.lstrip('/')}"
        resp = self._session.request(
            method=method,
            url=url,
            headers=self._headers(prefer_representation=prefer_representation),
            json=json_body,
            timeout=60,
        )
        if not resp.ok:
            logger.error("Dataverse %s %s failed (%s): %s", method, path, resp.status_code, resp.text)
            resp.raise_for_status()
        return resp

    def get_default_uom_and_schedule(self) -> tuple[str, str]:
        sched = self.request(
            "GET", "uomschedules?$filter=name eq 'Default Unit'&$select=uomscheduleid", False
        ).json().get("value", [])
        if not sched:
            sched = self.request("GET", "uomschedules?$top=1&$select=uomscheduleid", False).json()["value"]
        schedule_id = sched[0]["uomscheduleid"]

        uoms = self.request(
            "GET",
            f"uoms?$filter=_uomscheduleid_value eq {schedule_id}&$top=1&$select=uomid",
            False,
        ).json()["value"]
        return schedule_id, uoms[0]["uomid"]
