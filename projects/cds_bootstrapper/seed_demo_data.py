import logging
import os
from dotenv import load_dotenv
from dataverse_client import DataverseWebApiClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("cds.seed")


def upsert_account(client: DataverseWebApiClient, name: str, account_type_code: int, referral_code: str = "") -> str:
    resp = client.request("GET", f"accounts?$filter=name eq '{name}'&$select=accountid", include_solution=False)
    resp.raise_for_status()
    rows = resp.json().get("value", [])
    if rows:
        logger.info("Account '%s' already exists (%s).", name, rows[0]["accountid"])
        return rows[0]["accountid"]

    payload = {
        "name": name,
        "cds_account_type": account_type_code,
    }
    if referral_code:
        payload["cds_referral_code"] = referral_code

    create_resp = client.request(
        "POST",
        "accounts",
        payload=payload,
        include_solution=False,
        extra_headers={"Prefer": "return=representation"},
    )
    create_resp.raise_for_status()
    acc_id = create_resp.json()["accountid"]
    logger.info("Created Account '%s' (%s).", name, acc_id)
    return acc_id


def main() -> None:
    load_dotenv()
    client = DataverseWebApiClient(
        tenant_id=os.environ["TENANT_ID"],
        client_id=os.environ["CLIENT_ID"],
        client_secret=os.environ["CLIENT_SECRET"],
        dataverse_url=os.environ["DATAVERSE_URL"],
    )

    upsert_account(client, "Apex Cloud Advisors (Partner)", 715000002, referral_code="APEX2026")
    upsert_account(client, "Acme Logistics Corp (Client)", 715000000)
    upsert_account(client, "Ameren Grid Operations (Internal BU)", 715000001)
    logger.info("Demo accounts seeded successfully.")


if __name__ == "__main__":
    main()
