import datetime
import json
import sys
import zipfile
from pathlib import Path

UTILITY_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = UTILITY_DIR.parent if UTILITY_DIR.name.lower() == "utility" else UTILITY_DIR
DEFAULT_OUT_DIR = Path(r"C:\CDS\gem_upload")


def resolve_manifest(arg_path: str | None) -> Path:
    if arg_path:
        p = Path(arg_path)
        if not p.is_absolute():
            p = (PROJECT_ROOT / p).resolve()
        if not p.exists():
            raise FileNotFoundError(f"Manifest file not found: {p}")
        return p

    for candidate in (UTILITY_DIR / "bundle_request.json", PROJECT_ROOT / "bundle_request.json"):
        if candidate.exists():
            return candidate

    raise FileNotFoundError(
        "No bundle_request.json found. Drop bundle_request.json into Utility/ or pass its path as an argument."
    )


def expand_item(rel_pattern: str) -> list[Path]:
    """Resolve a file path, directory, or glob pattern relative to PROJECT_ROOT."""
    clean_pat = rel_pattern.replace("\\", "/").strip()
    candidate = (PROJECT_ROOT / clean_pat).resolve()

    if candidate.is_file():
        return [candidate]
    if candidate.is_dir():
        return sorted(
            p for p in candidate.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc")
        )

    matches = sorted(
        p for p in PROJECT_ROOT.glob(clean_pat)
        if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc")
    )
    return matches


def main() -> None:
    manifest_path = resolve_manifest(sys.argv[1] if len(sys.argv) > 1 else None)
    spec = json.loads(manifest_path.read_text(encoding="utf-8"))

    bundle_name = spec.get("bundle_name", "cds_review_bundle")
    out_dir = Path(spec.get("output_dir", str(DEFAULT_OUT_DIR)))
    out_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_path = out_dir / f"{bundle_name}_{timestamp}.zip"

    collected: dict[str, Path] = {}
    missing: list[str] = []

    for item in spec.get("items", []):
        matched = expand_item(item)
        if not matched:
            missing.append(item)
            continue
        for file_path in matched:
            try:
                arc_name = file_path.relative_to(PROJECT_ROOT).as_posix()
            except ValueError:
                arc_name = file_path.name
            collected[arc_name] = file_path

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for arc_name, file_path in sorted(collected.items()):
            zf.write(file_path, arc_name)
            print(f"[ADDED] {arc_name}")

        if missing:
            report = "Missing items requested in manifest:\n" + "\n".join(f"- {m}" for m in missing) + "\n"
            zf.writestr("_MISSING_FILES.txt", report)
            for m in missing:
                print(f"[MISSING] {m}")

    print(f"\n=== Created Upload Bundle ({len(collected)} files) ===")
    print(f"Upload file ready at: {zip_path}")


if __name__ == "__main__":
    main()
