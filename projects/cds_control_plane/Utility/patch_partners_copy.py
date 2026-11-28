from pathlib import Path

CONTROL_PLANE_ROOT = Path(__file__).resolve().parent.parent
PARTNERS_HTML = CONTROL_PLANE_ROOT / "app" / "static" / "partners.html"

TARGET_SNIPPET = (
    "Guaranteed 20% baseline recurring commission with higher percentage tiers unlocked by production volume, plus services pull-through."
)

ADDITION_HTML = (
    "Guaranteed 20% baseline recurring commission with higher percentage tiers unlocked by production volume, plus services pull-through. "
    "<strong class=\"text-amber-300\">Scale your revenue by configuring your own team or marketplace inside CDS.</strong>"
)

def main() -> None:
    if not PARTNERS_HTML.exists():
        raise FileNotFoundError(f"Could not find {PARTNERS_HTML}")

    html = PARTNERS_HTML.read_text(encoding="utf-8")
    if "configuring your own team or marketplace inside CDS" in html:
        print("[SKIP] Partner Economics team/marketplace callout already present in partners.html.")
        return

    if TARGET_SNIPPET not in html:
        raise RuntimeError(
            "Expected Partner Economics copy not found in app/static/partners.html. "
            "Please check the file content before patching."
        )

    updated_html = html.replace(TARGET_SNIPPET, ADDITION_HTML, 1)
    PARTNERS_HTML.write_text(updated_html, encoding="utf-8")
    print("[UPDATED] Added 'Scale your revenue by configuring your own team or marketplace inside CDS.' to Partner Economics card in app/static/partners.html.")

if __name__ == "__main__":
    main()
