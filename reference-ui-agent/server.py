"""
Reference UI Agent — backend bridge between the Studio frontend and DNotifier
==============================================================================

Why a backend is needed
------------------------
The Studio frontend is a static HTML page. It must NEVER hold the DNotifier
app secret — anyone who opens the page could read it and use your DNotifier
account. So the secret stays here, on your own machine / server, in `.env`,
and the frontend only talks to this backend:

    Studio (browser)  --POST /api/generate-->  server.py  --DNotifier SDK-->
    ui_agent.py workflow (analyzer -> planner -> builder -> reviewer)
    server.py  --HTML JSON-->  Studio preview

Run:
    pip install -r requirements.txt
    # .env in this folder:
    #   DNOTIFIER_APP_ID=app_...
    #   DNOTIFIER_SECRET=...
    python server.py            # serves the Studio at http://localhost:8000
    # or: uvicorn server:app --port 8000

Then open http://localhost:8000, upload a screenshot, and press
"Generate UI with DNotifier". The backend runs ui_agent.py as a subprocess
(so the tested CLI stays the single source of truth) and returns the
generated HTML. No keys are ever sent to the browser.

Security notes:
- This is a LOCAL dev server. CORS is open for localhost use only.
  Do not expose port 8000 publicly without adding auth + restricting CORS.
- The /api/generate response contains only the generated HTML and the
  agent's stdout tail — never the app secret.
"""

import asyncio
import os
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
UI_AGENT = BASE_DIR / "ui_agent.py"
STUDIO = BASE_DIR / "reference-ui-studio.html"

ALLOWED_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
MAX_IMAGE_MB = 10

app = FastAPI(title="Reference UI Agent — backend bridge")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000",
                   "http://localhost:3000", "http://127.0.0.1:3000",
                   "null"],  # local file:// preview
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def _keys_configured() -> bool:
    return bool(os.environ.get("DNOTIFIER_APP_ID")
                and os.environ.get("DNOTIFIER_SECRET"))


@app.get("/")
async def studio():
    """Serve the Studio frontend from the same origin (no CORS needed)."""
    if not STUDIO.exists():
        raise HTTPException(status_code=404, detail="reference-ui-studio.html not found")
    return FileResponse(STUDIO, media_type="text/html")


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "dnotifier_keys_configured": _keys_configured(),
        "ui_agent_exists": UI_AGENT.exists(),
        "note": "Set DNOTIFIER_APP_ID and DNOTIFIER_SECRET in .env to enable generation.",
    }


@app.post("/api/generate")
async def generate(
    image: UploadFile = File(...),
    prompt: str = Form(""),
    stack: str = Form("HTML + Tailwind CDN, single file"),
    builder_provider: str = Form("open_ai"),
    builder_model: str = Form("gpt-4o"),
):
    if not _keys_configured():
        raise HTTPException(
            status_code=400,
            detail="DNotifier keys missing. Add DNOTIFIER_APP_ID and "
                   "DNOTIFIER_SECRET to .env (or Colab Secrets) and restart server.py.",
        )
    if image.content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image type: {image.content_type}. "
                   "Use PNG, JPG, WebP or GIF.",
        )
    data = await image.read()
    if len(data) > MAX_IMAGE_MB * 1024 * 1024:
        raise HTTPException(status_code=400,
                            detail=f"Image too large (max {MAX_IMAGE_MB} MB).")

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        suffix = Path(image.filename or "reference.png").suffix or ".png"
        image_path = tmpdir / f"reference{suffix}"
        image_path.write_bytes(data)
        out_path = tmpdir / "output.html"

        cmd = [sys.executable, str(UI_AGENT),
               "--image", str(image_path), "--out", str(out_path),
               "--stack", stack,
               "--builder-provider", builder_provider,
               "--builder-model", builder_model]
        if prompt.strip():
            cmd += ["--prompt", prompt.strip()]

        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env={**os.environ},
        )
        try:
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=600)
        except asyncio.TimeoutError:
            proc.kill()
            raise HTTPException(status_code=504,
                                detail="Agent run timed out after 10 minutes.")
        log = stdout.decode("utf-8", errors="replace")
        if proc.returncode != 0 or not out_path.exists():
            raise HTTPException(
                status_code=500,
                detail="Agent run failed. Log tail:\n" + "\n".join(log.splitlines()[-25:]),
            )
        return JSONResponse({
            "html": out_path.read_text(encoding="utf-8"),
            "log_tail": "\n".join(log.splitlines()[-10:]),
        })


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
