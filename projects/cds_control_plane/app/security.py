import os
import secrets
from fastapi import Header, HTTPException, Query, status


def get_configured_admin_key() -> str:
    return os.getenv("CDS_ADMIN_KEY", "cds-operator-2026").strip()


def require_admin_access(
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    admin_key: str | None = Query(default=None),
) -> str:
    """Validate operator access via X-Admin-Key header or ?admin_key= query parameter."""
    expected = get_configured_admin_key()
    provided = (x_admin_key or admin_key or "").strip()
    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized: Valid operator access key required.",
        )
    return provided
