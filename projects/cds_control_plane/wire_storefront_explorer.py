from pathlib import Path

ROOT = Path(__file__).resolve().parent
main_py = ROOT / "app" / "main.py"

if main_py.exists():
    txt = main_py.read_text(encoding="utf-8")
    changed = False
    if "StaticFiles" not in txt:
        txt = "from fastapi.staticfiles import StaticFiles\n" + txt
        changed = True
    if 'app.mount("/static"' not in txt and "app = FastAPI" in txt:
        txt += '\napp.mount("/static", StaticFiles(directory="static"), name="static")\n'
        changed = True
    if changed:
        main_py.write_text(txt, encoding="utf-8")
        print("  [WIRED] Mounted /static directory in app/main.py")

# Inject script tag into any HTML file served under static/ or templates/ for the Storefront
tag_snippet = '<script src="/static/storefront_explore_bar.js" defer></script>'
injected = 0
for html_file in ROOT.rglob("*.html"):
    if "studio.html" in html_file.name:
        continue
    content = html_file.read_text(encoding="utf-8")
    if "</body>" in content and tag_snippet not in content:
        content = content.replace("</body>", f"  {tag_snippet}\n</body>")
        html_file.write_text(content, encoding="utf-8")
        injected += 1
        print(f"  [INJECTED] Added storefront_explore_bar.js to {html_file.relative_to(ROOT)}")

# Also check if UI HTML is generated inside app/routers/discover.py or app/ui.py
for py_file in (ROOT / "app").rglob("*.py"):
    content = py_file.read_text(encoding="utf-8")
    if "</body>" in content and tag_snippet not in content:
        content = content.replace("</body>", f"  {tag_snippet}\n</body>")
        py_file.write_text(content, encoding="utf-8")
        injected += 1
        print(f"  [INJECTED] Added storefront_explore_bar.js into {py_file.relative_to(ROOT)}")

print(f"=== Storefront Self-Guided Explorer Wiring Complete ({injected} target(s) updated) ===")
