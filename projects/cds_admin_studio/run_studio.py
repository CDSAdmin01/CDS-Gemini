import os
import sys
from pathlib import Path
import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse

STUDIO_DIR = Path(__file__).resolve().parent
CONTROL_PLANE_URL = os.getenv("CDS_CONTROL_PLANE_URL", "http://127.0.0.1:8000").rstrip("/")

app = FastAPI(
    title="CDS Control Plane Frontend Studio (Standalone Workspace)",
    description="Dedicated operator & QA frontend workspace consuming CDS Control Plane APIs.",
    version="1.0.0",
)


@app.get("/", response_class=HTMLResponse)
def serve_studio_ui() -> HTMLResponse:
    html_path = STUDIO_DIR / "static" / "studio.html"
    return HTMLResponse(content=html_path.read_text(encoding="utf-8"))


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"])
async def proxy_to_control_plane(path: str, request: Request) -> Response:
    """
    Forward all Frontend Studio UI requests directly to the Control Plane REST APIs
    (`http://127.0.0.1:8000/v1/...`), preserving X-Admin-Key headers, query params, and JSON/form payloads.
    """
    target_url = f"{CONTROL_PLANE_URL}/{path}"
    if request.url.query:
        target_url = f"{target_url}?{request.url.query}"

    headers = {"X-Admin-Group": os.getenv("CDS_ADMIN_GROUP", "Admin").strip()}
    for k, v in request.headers.items():
        if k.lower() in ("x-admin-key", "x-admin-email", "content-type", "accept"):
            headers[k] = v

    body = await request.body()
    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            upstream = await client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=body,
            )
    except httpx.ConnectError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot reach CDS Control Plane API at {CONTROL_PLANE_URL}. Ensure Uvicorn.py is running on port 8000.",
        ) from exc

    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/json"),
    )


def clear_console() -> None:
    try:
        os.system("cls" if os.name == "nt" else "clear")
    except Exception:
        pass
    sys.stdout.write("\033[2J\033[3J\033[H")
    sys.stdout.flush()


if __name__ == "__main__":
    clear_console()
    print("=== Starting CDS Control Plane Frontend Studio on http://127.0.0.1:8050 ===")
    print(f"=== Connected to Control Plane API: {CONTROL_PLANE_URL} ===")
    uvicorn.run("run_studio:app", host="127.0.0.1", port=8050, reload=True, app_dir=str(STUDIO_DIR))
