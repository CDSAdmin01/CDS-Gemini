import os
import re
import time
from pathlib import Path
from typing import Any, Optional
from app.iad_engine import get_iad_singleton, load_iad_domain
from app.services.dataverse import DataverseService

dv = DataverseService()

DEFAULT_RBAC_GROUPS: list[dict[str, Any]] = [
    {
        "slug": "super_admin",
        "label": "Super Admin (Global Admin)",
        "level": 100,
        "permissions": ["*"],
        "studio_tabs": ["scenarios", "catalog", "iad", "trials", "rbac"],
    },
    {
        "slug": "platform_admin",
        "label": "Platform Admin",
        "level": 80,
        "permissions": ["studio:*", "admin:*", "partners:*", "scenarios:*", "iad:*", "catalog:*", "trials:*"],
        "studio_tabs": ["scenarios", "catalog", "iad", "trials", "rbac"],
    },
    {
        "slug": "admin_user",
        "label": "Admin User (Internal Operator)",
        "level": 50,
        "permissions": ["studio:read", "catalog:write", "trials:write", "scenarios:seed"],
        "studio_tabs": ["scenarios", "catalog", "trials"],
    },
    {
        "slug": "restricted_admin",
        "label": "Restricted Admin (Partner / Scoped)",
        "level": 20,
        "permissions": ["studio:read_scoped", "trials:read_scoped", "partners:read"],
        "studio_tabs": ["trials"],
    },
]

DEFAULT_USER_ASSIGNMENTS: dict[str, str] = {
    "pierre@cleardatasolutionsinc.net": "platform_admin",
    "empl_user1@cleardatasolutionsinc.net": "admin_user",
    "partner1@cleardatasolutionsinc.net": "restricted_admin",
}

_USER_GROUP_CACHE: dict[str, tuple[float, Optional[str]]] = {}
_CACHE_TTL_SEC = 30.0


def invalidate_rbac_cache() -> None:
    _USER_GROUP_CACHE.clear()


def normalize_user_id(user_id: Optional[str]) -> str:
    return (user_id or "").strip().lower()


def user_assignment_cfg_name(user_id: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", normalize_user_id(user_id)).strip("_")[:85]
    return f"usr_{slug}"


def is_admin_studio_enabled() -> bool:
    """Check OS env, local .env file, or Dataverse I-A-D admin_studio_policy."""
    env_val = os.getenv("CDS_ENABLE_ADMIN_STUDIO", "").strip().lower()
    if env_val in ("1", "true", "yes"):
        return True
    if env_val in ("0", "false", "no"):
        return False

    env_file = Path(__file__).resolve().parent.parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if s.startswith("CDS_ENABLE_ADMIN_STUDIO="):
                val = s.split("=", 1)[1].strip().strip('"').strip("'").lower()
                if val in ("1", "true", "yes"):
                    return True
                if val in ("0", "false", "no"):
                    return False

    pol = get_iad_singleton("admin_studio_policy", {"enabled": True})
    return bool(pol.get("enabled", True))


def get_rbac_groups() -> list[dict[str, Any]]:
    """Load Group definitions (GroupID -> permissions & allowed Studio tabs) from Dataverse."""
    defaults_by_slug = {g["slug"]: g for g in DEFAULT_RBAC_GROUPS}
    rows = load_iad_domain("admin_rbac_groups")
    if not rows:
        return DEFAULT_RBAC_GROUPS

    groups: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()
    for r in rows:
        slug = r.get("slug") or r.get("key")
        if not slug:
            continue
        seen_slugs.add(slug)
        default_grp = defaults_by_slug.get(slug, {})
        groups.append(
            {
                "slug": slug,
                "label": r.get("label") or default_grp.get("label") or slug,
                "level": int(r.get("level", default_grp.get("level", 10))),
                "permissions": r.get("permissions") or default_grp.get("permissions") or [],
                "studio_tabs": r.get("studio_tabs") or default_grp.get("studio_tabs") or ["trials"],
            }
        )

    for slug, def_g in defaults_by_slug.items():
        if slug not in seen_slugs:
            groups.append(def_g)

    return sorted(groups, key=lambda g: g.get("level", 0), reverse=True)


def list_user_assignments() -> list[dict[str, Any]]:
    """Return all TBL(UserID, UserGroup) rows from Dataverse merged with defaults."""
    by_user: dict[str, dict[str, Any]] = {
        uid: {"user_id": uid, "group_id": gid, "source": "default_seed", "is_active": True}
        for uid, gid in DEFAULT_USER_ASSIGNMENTS.items()
    }
    rows = load_iad_domain("admin_user_assignments")
    for r in rows:
        uid = normalize_user_id(r.get("user_id") or r.get("label"))
        gid = (r.get("group_id") or "").strip()
        if uid and gid:
            by_user[uid] = {
                "user_id": uid,
                "group_id": gid,
                "source": "dataverse",
                "is_active": True,
            }
    return sorted(by_user.values(), key=lambda x: x["user_id"])


def resolve_group_id_for_user(user_id: Optional[str]) -> Optional[str]:
    """
    Step 1 of TBL(UserID, UserGroup) lookup:
    Given a normalized UserID (email), perform an exact indexed lookup in Dataverse
    (`cds_domain eq 'admin_user_assignments' and cds_name eq 'usr_<user_id>'`) to return GroupID.
    """
    clean_uid = normalize_user_id(user_id)
    if not clean_uid:
        return None

    # 1. Global Super Admin env override
    env_super = [e.strip().lower() for e in os.getenv("CDS_SUPER_ADMIN_EMAILS", "").split(",") if e.strip()]
    if clean_uid in env_super:
        return "super_admin"

    # 2. Check TTL cache
    now = time.time()
    cached = _USER_GROUP_CACHE.get(clean_uid)
    if cached and (now - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]

    # 3. Indexed O(1) lookup in Dataverse TBL(UserID, UserGroup)
    cfg_name = user_assignment_cfg_name(clean_uid)
    group_id: Optional[str] = None
    try:
        resp = dv.request(
            "GET",
            f"cds_iad_configs?$filter=cds_domain eq 'admin_user_assignments' and cds_name eq '{cfg_name}' and cds_is_active eq true"
            "&$select=cds_payload_json",
            prefer_representation=False,
        )
        if resp.ok:
            vals = resp.json().get("value", [])
            if vals:
                import json
                payload = json.loads(vals[0].get("cds_payload_json") or "{}")
                group_id = (payload.get("group_id") or "").strip() or None
    except Exception:
        pass

    # 4. Fallback to built-in seed assignments if not yet overridden in Dataverse
    if not group_id:
        group_id = DEFAULT_USER_ASSIGNMENTS.get(clean_uid)

    _USER_GROUP_CACHE[clean_uid] = (now, group_id)
    return group_id


def resolve_permissions_by_group(group_id: Optional[str]) -> dict[str, Any]:
    """
    Step 2 of TBL(UserID, UserGroup) pattern:
    Accept GroupID directly and return the full authorization & UI capability profile.
    """
    studio_enabled = is_admin_studio_enabled()
    if not studio_enabled or not group_id:
        return {
            "admin_enabled": studio_enabled,
            "is_admin": False,
            "group_slug": None,
            "group_label": None,
            "level": 0,
            "permissions": [],
            "studio_tabs": [],
            "studio_url": None,
        }

    groups_by_slug = {g["slug"]: g for g in get_rbac_groups()}
    grp = groups_by_slug.get(group_id)
    if not grp:
        return {
            "admin_enabled": True,
            "is_admin": False,
            "group_slug": group_id,
            "group_label": None,
            "level": 0,
            "permissions": [],
            "studio_tabs": [],
            "studio_url": None,
        }

    return {
        "admin_enabled": True,
        "is_admin": True,
        "group_slug": grp["slug"],
        "group_label": grp["label"],
        "level": grp["level"],
        "permissions": grp["permissions"],
        "studio_tabs": grp["studio_tabs"],
        "studio_url": os.getenv("CDS_ADMIN_STUDIO_URL", "/v1/discover/admin-portal"),
    }


def resolve_user_admin_context(email: Optional[str]) -> dict[str, Any]:
    """Full pipeline: UserID -> resolve_group_id_for_user(UserID) -> resolve_permissions_by_group(GroupID)."""
    group_id = resolve_group_id_for_user(email)
    ctx = resolve_permissions_by_group(group_id)
    ctx["user_id"] = normalize_user_id(email)
    return ctx
