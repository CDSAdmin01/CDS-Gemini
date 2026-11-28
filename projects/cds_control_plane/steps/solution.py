import logging
from typing import Any, Dict
from dataverse_client import DataverseWebApiClient

logger = logging.getLogger("cds.bootstrap.solution")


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
