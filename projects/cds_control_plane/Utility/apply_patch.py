from datetime import datetime, timezone
import glob
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

CONTROL_PLANE_ROOT = Path(__file__).resolve().parent.parent
UTILITY_DIR = Path(__file__).resolve().parent
ARCHIVE_DIR = UTILITY_DIR / "archive"


def file_metadata_line(path: Path) -> str:
    """Return human-readable file properties (name, path, size, mtime UTC, SHA-256) for log diagnostics."""
    if not path.exists():
        return f"Name={path.name} | Path={path} | Status=MISSING"
    st = path.stat()
    mtime_iso = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    sha256 = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    return (
        f"Name={path.name} | Size={st.st_size:,} bytes | "
        f"Modified={mtime_iso} | SHA256={sha256} | Path={path}"
    )


def cleanup_stale_outputs() -> list[str]:
    """Remove stale bootstrap_output*.log and *.output files so old logs are never re-attached."""
    removed: list[str] = []
    patterns = [
        CONTROL_PLANE_ROOT / "*.output",
        CONTROL_PLANE_ROOT / "bootstrap_output*.log",
        UTILITY_DIR / "*.output",
        UTILITY_DIR / "bootstrap_output*.log",
        CONTROL_PLANE_ROOT.parent / "cds_bootstrapper" / "*.output",
        CONTROL_PLANE_ROOT.parent / "cds_bootstrapper" / "bootstrap_output*.log",
    ]
    for pat in patterns:
        for file_path in glob.glob(str(pat)):
            try:
                os.remove(file_path)
                removed.append(file_path)
                print(f"[CLEANUP] Removed stale log/output file: {file_path}")
            except OSError:
                pass
    return removed


def ensure_routers_wired() -> None:
    """Register advisor.router unconditionally, and gate studio.router behind CDS_ENABLE_ADMIN_STUDIO=true (Admin group only)."""
    main_py = CONTROL_PLANE_ROOT / "app" / "main.py"
    if not main_py.exists():
        return
    txt = main_py.read_text(encoding="utf-8")
    changed = False

    if "import os" not in txt:
        txt = "import os\n" + txt
        changed = True

    for pub_r in ("advisor", "solutions", "doc_governance"):
        if pub_r not in txt and "from app.routers import " in txt:
            txt = txt.replace("from app.routers import ", f"from app.routers import {pub_r}, ", 1)
            changed = True
        if f"app.include_router({pub_r}.router)" not in txt and "app.include_router(" in txt:
            txt = txt.replace("app.include_router(", f"app.include_router({pub_r}.router)\napp.include_router(", 1)
            changed = True

    # Mount studio.router (include_in_schema=False + require_studio_admin enforces is_admin_studio_enabled() & Admin key/group)
    if 'if os.getenv("CDS_ENABLE_ADMIN_STUDIO", "false").strip().lower() in ("1", "true", "yes"):\n    app.include_router(studio.router)' in txt:
        txt = txt.replace(
            'if os.getenv("CDS_ENABLE_ADMIN_STUDIO", "false").strip().lower() in ("1", "true", "yes"):\n    app.include_router(studio.router)',
            'app.include_router(studio.router)',
        )
        changed = True
    else:
        if "studio" not in txt and "from app.routers import " in txt:
            txt = txt.replace("from app.routers import ", "from app.routers import studio, ", 1)
            changed = True
        if "app.include_router(studio.router)" not in txt and "app.include_router(" in txt:
            txt = txt.replace("app.include_router(", "app.include_router(studio.router)\napp.include_router(", 1)
            changed = True

    if changed:
        main_py.write_text(txt, encoding="utf-8")
        print("  [WIRED] Gated studio.router behind CDS_ENABLE_ADMIN_STUDIO=true in app/main.py")


def find_latest_patch() -> Path | None:
    zips = sorted(UTILITY_DIR.glob("cds_patch_*.zip"), key=lambda p: p.stat().st_mtime)
    return zips[-1] if zips else None


def clear_console() -> None:
    """Clear the terminal/VS Code integrated output console cleanly before a run."""
    try:
        os.system("cls" if os.name == "nt" else "clear")
    except Exception:
        pass
    # Also emit ANSI clear-screen + scrollback reset for modern terminals (VS Code / Windows Terminal)
    sys.stdout.write("\033[2J\033[3J\033[H")
    sys.stdout.flush()


def main() -> None:
    clear_console()
    start_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    removed_files = cleanup_stale_outputs()
    patch_zip = find_latest_patch()

    log_lines: list[str] = [
        "================================================================================",
        "CDS CONTROL PLANE PATCH & BOOTSTRAP EXECUTION LOG",
        f"Timestamp (UTC) : {start_ts}",
        f"Script Executed : {Path(__file__).resolve()}",
        f"Working Dir     : {Path.cwd()}",
        f"Control Plane   : {CONTROL_PLANE_ROOT}",
        f"Python Runtime  : {sys.executable} ({platform.python_version()})",
        f"Stale Removed   : {len(removed_files)} file(s)",
        "================================================================================",
    ]

    if not patch_zip:
        msg = "[INFO] No cds_patch_*.zip found in Utility/. Nothing to apply."
        print(msg)
        log_lines.append(msg)
        (CONTROL_PLANE_ROOT / "bootstrap_output.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        return

    log_lines.append(f"[PATCH ARCHIVE] {file_metadata_line(patch_zip)}")
    print(f"=== Applying Patch: {patch_zip.name} ===")

    temp_dir = UTILITY_DIR / "_extracted_patch"
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(patch_zip, "r") as zf:
        zf.extractall(temp_dir)

    manifest_path = temp_dir / "apply_patch.json"
    if not manifest_path.exists():
        raise FileNotFoundError("apply_patch.json missing inside patch zip.")

    instructions = json.loads(manifest_path.read_text(encoding="utf-8"))
    desc = instructions.get("description", "")
    print(f"[DESC] {desc}")
    log_lines.append(f"[PATCH VERSION] {instructions.get('patch_version', 'unknown')} — {desc}")
    log_lines.append("")
    log_lines.append("--- COPIED FILES & PROPERTIES ---")

    for item in instructions.get("copy_files", []):
        src = temp_dir / item["src"]
        dest = (CONTROL_PLANE_ROOT / item["dest"]).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        props = file_metadata_line(dest)
        print(f"  [COPIED] {props}")
        log_lines.append(f"  [COPIED] {props}")

    ensure_routers_wired()
    log_lines.append("")
    log_lines.append("--- POST-COMMANDS & SUBPROCESS OUTPUT ---")

    for cmd in instructions.get("post_commands", []):
        resolved = [sys.executable if part == "{python}" else part for part in cmd]
        cmd_str = " ".join(resolved)
        print(f"  [EXEC] {cmd_str}")
        log_lines.append(f"  [EXEC] {cmd_str}")
        if len(resolved) >= 2 and resolved[1].endswith(".py"):
            script_path = (CONTROL_PLANE_ROOT / resolved[1]).resolve()
            log_lines.append(f"  [SCRIPT PROPS] {file_metadata_line(script_path)}")

        proc = subprocess.run(
            resolved,
            cwd=str(CONTROL_PLANE_ROOT),
            capture_output=True,
            text=True,
        )
        if proc.stdout:
            print(proc.stdout, end="")
            log_lines.append(proc.stdout.rstrip())
        if proc.stderr:
            print(proc.stderr, end="", file=sys.stderr)
            log_lines.append("[STDERR]\n" + proc.stderr.rstrip())
        if proc.returncode != 0:
            log_lines.append(f"[ERROR] Command exited with code {proc.returncode}")
            (CONTROL_PLANE_ROOT / "bootstrap_output.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
            raise subprocess.CalledProcessError(proc.returncode, resolved)

    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    archived_dest = ARCHIVE_DIR / patch_zip.name
    if archived_dest.exists():
        archived_dest.unlink()
    shutil.move(str(patch_zip), str(archived_dest))
    shutil.rmtree(temp_dir, ignore_errors=True)

    done_msg = f"=== Patch {patch_zip.name} applied & archived cleanly at {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} ==="
    print(done_msg)
    log_lines.append("")
    log_lines.append(done_msg)

    final_log = CONTROL_PLANE_ROOT / "bootstrap_output.log"
    existing_bs = final_log.read_text(encoding="utf-8") if final_log.exists() else ""
    if existing_bs and "=== Applying manifest:" in existing_bs:
        log_lines.append("")
        log_lines.append("--- DATAVERSE BOOTSTRAPPER DETAIL ---")
        log_lines.append(existing_bs.rstrip())
    final_log.write_text("\n".join(log_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
