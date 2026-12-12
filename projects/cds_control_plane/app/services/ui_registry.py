import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

DB_PATH = Path("data/governancefirst_ui.db")

SYSTEM_ELEMENTS: list[dict[str, Any]] = [
    {
        "id": "el_admin_portal_nav",
        "name": "admin_portal_nav",
        "desc": "Role-gated entry point to GovernanceFirst Admin Studio",
        "label": "🛡️ Admin Portal",
        "default_label_css": "text-xs px-3 py-1.5 rounded-md border border-indigo-500/50 bg-indigo-950/60 text-indigo-200 hover:border-indigo-400 font-medium transition whitespace-nowrap",
        "data_type": "nav_action",
        "data_payload": {"href_template": "/v1/studio?login=true&email={email}"},
        "default_data_css": "",
        "min_role_level": 40,
        "requires_clear": False,
        "extended_props": {"security_by_omission": True},
    },
    {
        "id": "el_workload_sources",
        "name": "workload_sources",
        "desc": "6-row governed ingestion source selector with Clear verification gate",
        "label": "2. Workload Data Source *",
        "default_label_css": "block text-slate-300 font-semibold mb-1.5 text-xs",
        "data_type": "choice_table",
        "data_payload": {
            "columns": ["Data Source", "Action", "Additional Note"],
            "rows": [
                {"id": "default", "label": "Process with CDS Default Files", "action_type": "ready", "action_label": "Ready", "note": "Pre-calibrated benchmark schema", "requires_clear": False},
                {"id": "csv", "label": "Upload Your CSV", "action_type": "file", "accept": ".csv", "action_label": "Upload File", "note": "Schema & cost metrics CSV", "requires_clear": False},
                {"id": "json", "label": "Upload Your JSON", "action_type": "file", "accept": ".json", "action_label": "Upload File", "note": "Catalog / workload manifest JSON", "requires_clear": False},
                {"id": "aws", "label": "Link to AWS Storage", "action_type": "uri", "placeholder": "s3://bucket/prefix", "note": "Requires Clear Verification", "requires_clear": True},
                {"id": "azure", "label": "Link to Azure Storage", "action_type": "uri", "placeholder": "abfss://container@acct", "note": "Requires Clear Verification", "requires_clear": True},
                {"id": "webservice", "label": "Connect to WebService", "action_type": "uri", "placeholder": "https://api.example.com", "note": "Requires Clear Verification", "requires_clear": True},
            ],
        },
        "default_data_css": "w-full text-left border-collapse text-xs",
        "min_role_level": 0,
        "requires_clear": False,
        "extended_props": {"table_wrapper_css": "overflow-hidden rounded-lg border border-slate-700 bg-slate-950/90"},
    },
    {
        "id": "el_zero_pii_badge",
        "name": "zero_pii_guarantee",
        "desc": "Cryptographic Zero-PII execution assurance KPI card",
        "label": "Zero-PII Execution Guarantee",
        "default_label_css": "text-[11px] uppercase tracking-wider text-emerald-400 font-bold",
        "data_type": "kpi_card",
        "data_payload": {"value": "100% Client-Side / BYOC", "subtext": "No customer row data leaves your tenant boundary"},
        "default_data_css": "text-lg font-extrabold text-white mt-1",
        "min_role_level": 0,
        "requires_clear": False,
        "extended_props": {"card_css": "bg-slate-900/90 border border-emerald-500/30 rounded-xl p-4"},
    },
    {
        "id": "el_compute_markup_kpi",
        "name": "compute_markup_kpi",
        "desc": "Commercial transparency metric for compute pass-through",
        "label": "Compute & Egress Markup",
        "default_label_css": "text-[11px] uppercase tracking-wider text-sky-400 font-bold",
        "data_type": "kpi_card",
        "data_payload": {"value": "$0 Markup", "subtext": "Direct Azure, Fabric, Databricks & AWS billing"},
        "default_data_css": "text-lg font-extrabold text-white mt-1",
        "min_role_level": 0,
        "requires_clear": False,
        "extended_props": {"card_css": "bg-slate-900/90 border border-sky-500/30 rounded-xl p-4"},
    },
    {
        "id": "el_deployment_velocity_kpi",
        "name": "deployment_velocity_kpi",
        "desc": "Time-to-governance benchmark metric",
        "label": "Production Deployment Velocity",
        "default_label_css": "text-[11px] uppercase tracking-wider text-amber-400 font-bold",
        "data_type": "kpi_card",
        "data_payload": {"value": "14 Days", "subtext": "Zero-copy Delta Sharing & Purview Gate Manager"},
        "default_data_css": "text-lg font-extrabold text-white mt-1",
        "min_role_level": 0,
        "requires_clear": False,
        "extended_props": {"card_css": "bg-slate-900/90 border border-amber-500/30 rounded-xl p-4"},
    },
]

SYSTEM_GROUPS: list[dict[str, Any]] = [
    {"group_id": "page_storefront", "parent_group_id": None, "container_type": "page", "title": "GovernanceFirst Storefront", "element_id": None, "sort_order": 10, "min_role_level": 0},
    {"group_id": "blk_nav_actions", "parent_group_id": "page_storefront", "container_type": "block", "title": "Top Navigation Actions", "element_id": None, "sort_order": 5, "min_role_level": 40},
    {"group_id": "box_admin_nav", "parent_group_id": "blk_nav_actions", "container_type": "box", "title": "Admin Launcher", "element_id": "el_admin_portal_nav", "sort_order": 10, "min_role_level": 40},
    {"group_id": "blk_trust_kpis", "parent_group_id": "page_storefront", "container_type": "block", "title": "Governed Executive Metrics", "element_id": None, "sort_order": 15, "min_role_level": 0},
    {"group_id": "box_kpi_pii", "parent_group_id": "blk_trust_kpis", "container_type": "box", "title": "Zero-PII KPI", "element_id": "el_zero_pii_badge", "sort_order": 10, "min_role_level": 0},
    {"group_id": "box_kpi_markup", "parent_group_id": "blk_trust_kpis", "container_type": "box", "title": "Markup KPI", "element_id": "el_compute_markup_kpi", "sort_order": 20, "min_role_level": 0},
    {"group_id": "box_kpi_velocity", "parent_group_id": "blk_trust_kpis", "container_type": "box", "title": "Velocity KPI", "element_id": "el_deployment_velocity_kpi", "sort_order": 30, "min_role_level": 0},
    {"group_id": "blk_advisor_inputs", "parent_group_id": "page_storefront", "container_type": "block", "title": "Workload Ingestion Matrix", "element_id": None, "sort_order": 25, "min_role_level": 0},
    {"group_id": "box_workload_table", "parent_group_id": "blk_advisor_inputs", "container_type": "box", "title": "Workload Source Table", "element_id": "el_workload_sources", "sort_order": 10, "min_role_level": 0},
]


class UIRegistryService:
    """Two-table I-A-D UI Registry with System Foundation + Tenant Copy-on-Write Overrides."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout=30000;")
            conn.execute("PRAGMA journal_mode=DELETE;")
            conn.execute("PRAGMA synchronous=NORMAL;")
        except Exception:
            pass
        return conn

    def _init_db(self) -> None:
        import time
        for attempt in range(6):
            try:
                self._init_db_once()
                return
            except sqlite3.OperationalError as exc:
                if "locked" in str(exc).lower() and attempt < 5:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise

    def _init_db_once(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS gf_ui_elements (
                    id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL DEFAULT 'system',
                    base_element_id TEXT,
                    name TEXT NOT NULL,
                    desc TEXT DEFAULT '',
                    label TEXT NOT NULL,
                    default_label_css TEXT DEFAULT '',
                    data_type TEXT NOT NULL,
                    data_payload TEXT NOT NULL,
                    default_data_css TEXT DEFAULT '',
                    extended_props TEXT DEFAULT '{}',
                    min_role_level INTEGER NOT NULL DEFAULT 0,
                    requires_clear INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (id, tenant_id)
                );

                CREATE TABLE IF NOT EXISTS gf_ui_layout_groups (
                    group_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL DEFAULT 'system',
                    status TEXT NOT NULL DEFAULT 'published',
                    parent_group_id TEXT,
                    container_type TEXT NOT NULL,
                    title TEXT DEFAULT '',
                    element_id TEXT,
                    sort_order INTEGER NOT NULL DEFAULT 10,
                    override_label_css TEXT DEFAULT '',
                    override_data_css TEXT DEFAULT '',
                    min_role_level INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (group_id, tenant_id, status)
                );
                """
            )
            for el in SYSTEM_ELEMENTS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO gf_ui_elements
                    (id, tenant_id, base_element_id, name, desc, label, default_label_css, data_type, data_payload, default_data_css, extended_props, min_role_level, requires_clear)
                    VALUES (?, 'system', NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        el["id"],
                        el["name"],
                        el["desc"],
                        el["label"],
                        el["default_label_css"],
                        el["data_type"],
                        json.dumps(el["data_payload"]),
                        el["default_data_css"],
                        json.dumps(el.get("extended_props", {})),
                        int(el["min_role_level"]),
                        1 if el.get("requires_clear") else 0,
                    ),
                )
            for grp in SYSTEM_GROUPS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO gf_ui_layout_groups
                    (group_id, tenant_id, status, parent_group_id, container_type, title, element_id, sort_order, min_role_level)
                    VALUES (?, 'system', 'published', ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        grp["group_id"],
                        grp["parent_group_id"],
                        grp["container_type"],
                        grp["title"],
                        grp["element_id"],
                        int(grp["sort_order"]),
                        int(grp["min_role_level"]),
                    ),
                )

    def get_library(self, tenant_id: str, user_level: int) -> list[dict[str, Any]]:
        """Return system foundation elements merged with tenant Copy-on-Write overrides."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM gf_ui_elements WHERE tenant_id IN ('system', ?) AND min_role_level <= ?",
                (tenant_id, user_level),
            ).fetchall()

        merged: dict[str, dict[str, Any]] = {}
        # Load system first, then let tenant override
        for r in sorted(rows, key=lambda x: 0 if x["tenant_id"] == "system" else 1):
            item = dict(r)
            item["data_payload"] = json.loads(item["data_payload"])
            item["extended_props"] = json.loads(item["extended_props"] or "{}")
            item["requires_clear"] = bool(item["requires_clear"])
            merged[item["id"]] = item
        return list(merged.values())

    def upsert_tenant_element(self, tenant_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Create or Copy-on-Write override an element for a tenant while enforcing system governance floors."""
        el_id = payload["id"].strip()
        with self._conn() as conn:
            sys_row = conn.execute(
                "SELECT * FROM gf_ui_elements WHERE id = ? AND tenant_id = 'system'",
                (el_id,),
            ).fetchone()

            floor_level = int(sys_row["min_role_level"]) if sys_row else 0
            floor_clear = bool(sys_row["requires_clear"]) if sys_row else False

            requested_level = int(payload.get("min_role_level", floor_level))
            enforced_level = max(floor_level, requested_level)
            enforced_clear = True if floor_clear else bool(payload.get("requires_clear", False))

            name = payload.get("name") or (sys_row["name"] if sys_row else el_id)
            desc = payload.get("desc", sys_row["desc"] if sys_row else "")
            label = payload.get("label") or (sys_row["label"] if sys_row else el_id)
            default_label_css = payload.get("default_label_css", sys_row["default_label_css"] if sys_row else "")
            data_type = payload.get("data_type") or (sys_row["data_type"] if sys_row else "kpi_card")
            data_payload = payload.get("data_payload") if "data_payload" in payload else (json.loads(sys_row["data_payload"]) if sys_row else {})
            default_data_css = payload.get("default_data_css", sys_row["default_data_css"] if sys_row else "")
            extended_props = payload.get("extended_props") if "extended_props" in payload else (json.loads(sys_row["extended_props"]) if sys_row else {})

            conn.execute(
                """
                INSERT INTO gf_ui_elements
                (id, tenant_id, base_element_id, name, desc, label, default_label_css, data_type, data_payload, default_data_css, extended_props, min_role_level, requires_clear)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id, tenant_id) DO UPDATE SET
                    label = excluded.label,
                    desc = excluded.desc,
                    default_label_css = excluded.default_label_css,
                    data_type = excluded.data_type,
                    data_payload = excluded.data_payload,
                    default_data_css = excluded.default_data_css,
                    extended_props = excluded.extended_props,
                    min_role_level = excluded.min_role_level,
                    requires_clear = excluded.requires_clear
                """,
                (
                    el_id,
                    tenant_id,
                    el_id if sys_row else None,
                    name,
                    desc,
                    label,
                    default_label_css,
                    data_type,
                    json.dumps(data_payload),
                    default_data_css,
                    json.dumps(extended_props),
                    enforced_level,
                    1 if enforced_clear else 0,
                ),
            )
        return {"id": el_id, "tenant_id": tenant_id, "min_role_level": enforced_level, "requires_clear": enforced_clear}

    def save_tenant_composition(
        self, tenant_id: str, groups: list[dict[str, Any]], status: str = "draft"
    ) -> dict[str, Any]:
        """Persist a tenant's page -> block -> box composition tree (max depth 4)."""
        valid_types = {"page", "block", "box"}
        with self._conn() as conn:
            conn.execute(
                "DELETE FROM gf_ui_layout_groups WHERE tenant_id = ? AND status = ?",
                (tenant_id, status),
            )
            for g in groups:
                ctype = g.get("container_type", "box")
                if ctype not in valid_types:
                    raise ValueError(f"Invalid container_type: {ctype}")
                conn.execute(
                    """
                    INSERT INTO gf_ui_layout_groups
                    (group_id, tenant_id, status, parent_group_id, container_type, title, element_id, sort_order, override_label_css, override_data_css, min_role_level)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        g["group_id"],
                        tenant_id,
                        status,
                        g.get("parent_group_id"),
                        ctype,
                        g.get("title", ""),
                        g.get("element_id"),
                        int(g.get("sort_order", 10)),
                        g.get("override_label_css", ""),
                        g.get("override_data_css", ""),
                        int(g.get("min_role_level", 0)),
                    ),
                )
        return {"tenant_id": tenant_id, "status": status, "group_count": len(groups)}

    def publish_tenant_composition(self, tenant_id: str) -> dict[str, Any]:
        """Promote a tenant's draft composition tree to published atomically."""
        with self._conn() as conn:
            drafts = conn.execute(
                "SELECT * FROM gf_ui_layout_groups WHERE tenant_id = ? AND status = 'draft'",
                (tenant_id,),
            ).fetchall()
            if not drafts:
                return {"tenant_id": tenant_id, "published": 0, "message": "No draft composition found"}
            conn.execute(
                "DELETE FROM gf_ui_layout_groups WHERE tenant_id = ? AND status = 'published'",
                (tenant_id,),
            )
            for d in drafts:
                conn.execute(
                    """
                    INSERT INTO gf_ui_layout_groups
                    (group_id, tenant_id, status, parent_group_id, container_type, title, element_id, sort_order, override_label_css, override_data_css, min_role_level)
                    VALUES (?, ?, 'published', ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        d["group_id"],
                        tenant_id,
                        d["parent_group_id"],
                        d["container_type"],
                        d["title"],
                        d["element_id"],
                        d["sort_order"],
                        d["override_label_css"],
                        d["override_data_css"],
                        d["min_role_level"],
                    ),
                )
        return {"tenant_id": tenant_id, "published": len(drafts)}

    def compose_tree(
        self, tenant_id: str, user_level: int, page_id: str = "page_storefront", status: str = "published"
    ) -> dict[str, Any]:
        """Assemble the RBAC-filtered page -> block -> box -> element JSON tree."""
        elements_by_id = {e["id"]: e for e in self.get_library(tenant_id=tenant_id, user_level=user_level)}
        with self._conn() as conn:
            tenant_rows = conn.execute(
                "SELECT * FROM gf_ui_layout_groups WHERE tenant_id = ? AND status = ? AND min_role_level <= ? ORDER BY sort_order",
                (tenant_id, status, user_level),
            ).fetchall()
            if tenant_rows:
                raw_groups = [dict(r) for r in tenant_rows]
            else:
                sys_rows = conn.execute(
                    "SELECT * FROM gf_ui_layout_groups WHERE tenant_id = 'system' AND status = 'published' AND min_role_level <= ? ORDER BY sort_order",
                    (user_level,),
                ).fetchall()
                raw_groups = [dict(r) for r in sys_rows]

        nodes: dict[str, dict[str, Any]] = {}
        for g in raw_groups:
            el = elements_by_id.get(g["element_id"]) if g.get("element_id") else None
            if g.get("element_id") and not el:
                # Element omitted due to RBAC level (Security by Omission)
                continue
            if el:
                el = dict(el)
                el["effective_label_css"] = g.get("override_label_css") or el["default_label_css"]
                el["effective_data_css"] = g.get("override_data_css") or el["default_data_css"]
            g["element"] = el
            g["children"] = []
            nodes[g["group_id"]] = g

        for g in nodes.values():
            pid = g.get("parent_group_id")
            if pid and pid in nodes:
                nodes[pid]["children"].append(g)

        for g in nodes.values():
            g["children"].sort(key=lambda x: x["sort_order"])

        return nodes.get(page_id, {"group_id": page_id, "container_type": "page", "children": []})
