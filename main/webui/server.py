"""
webui/server.py — FastAPI application factory, CORS setup, and router mounting.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager

from starlette.concurrency import run_in_threadpool
from pathlib import Path

# pyrefly: ignore[missing-import]
from fastapi import FastAPI
# pyrefly: ignore[missing-import]
from fastapi.middleware.cors import CORSMiddleware
# pyrefly: ignore[missing-import]
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from webui.jobs.manager import JobManager
from webui.settings import STATIC_DIR, WEBUI_DEV_MODE
from webui.routers import system, scripts, media, jobs, sheets, drive


def _is_harmless_win_disconnect(context: dict) -> bool:
    """Returns True for Windows Proactor WinError 10054 noise in _call_connection_lost."""
    exc = context.get("exception")
    if not isinstance(exc, ConnectionResetError) or getattr(exc, "winerror", None) != 10054:
        return False
    msg = str(context.get("message", ""))
    handle_repr = repr(context.get("handle", ""))
    return "_call_connection_lost" in msg or "_call_connection_lost" in handle_repr


def create_app(base_dir: Path | None = None) -> FastAPI:
    """Builds and configures the FastAPI application."""
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        loop = None
        prev_handler = None
        installed = False
        if sys.platform == "win32":
            loop = asyncio.get_running_loop()
            prev_handler = loop.get_exception_handler()

            def _win_disconnect_handler(active_loop: asyncio.AbstractEventLoop, context: dict) -> None:
                if _is_harmless_win_disconnect(context):
                    return
                if prev_handler is not None:
                    prev_handler(active_loop, context)
                else:
                    active_loop.default_exception_handler(context)

            loop.set_exception_handler(_win_disconnect_handler)
            installed = True
        try:
            yield
        finally:
            if installed and loop is not None:
                loop.set_exception_handler(prev_handler)
            await run_in_threadpool(app.state.job_manager.close)

    app = FastAPI(
        lifespan=lifespan,
        title="LingoVerse Shorts Studio API",
        description="Localhost REST and WebSocket API for AI Shorts Automation.",
        version="1.0.0",
    )

    catalog = scripts.ScriptCatalog(base_dir or BASE_DIR)
    sheets_workspace = sheets.SheetsWorkspace()
    app.state.job_manager = JobManager(base_dir, on_job_finished=catalog.invalidate)
    app.state.base_dir = base_dir

    @app.middleware("http")
    async def bind_workspace(request, call_next):
        token = scripts._catalog.set(catalog)
        sheets_token = sheets._workspace.set(sheets_workspace)
        try:
            return await call_next(request)
        finally:
            sheets._workspace.reset(sheets_token)
            scripts._catalog.reset(token)

    # CORS configuration: allows Vite dev server when WEBUI_DEV_MODE is enabled
    origins = ["http://127.0.0.1:8190", "http://localhost:8190"]
    if WEBUI_DEV_MODE:
        origins.extend([
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:3000",
            "http://localhost:3000",
        ])

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Health probe
    @app.get("/healthz")
    def health_check():
        return {"status": "ok"}

    # Include API Routers
    app.include_router(system.router)
    app.include_router(scripts.router)
    app.include_router(media.router)
    app.include_router(jobs.router)
    app.include_router(jobs.ws_router)
    app.include_router(sheets.router)
    app.include_router(drive.router)

    # Serve SPA index.html with strict no-cache headers so browsers always load the latest bundle
    @app.get("/", include_in_schema=False)
    def serve_spa():
        index_file = STATIC_DIR / "index.html"
        if index_file.exists():
            # pyrefly: ignore[missing-import]
            from fastapi.responses import FileResponse
            return FileResponse(
                str(index_file),
                headers={
                    "Cache-Control": "no-cache, no-store, must-revalidate",
                    "Pragma": "no-cache",
                    "Expires": "0",
                },
            )
        # pyrefly: ignore[missing-import]
        from fastapi.responses import HTMLResponse
        return HTMLResponse("<h1>WebUI static bundle not found. Please build frontend first.</h1>")

    # Mount static assets directory for Single Page Application
    if STATIC_DIR.exists():
        app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")

    return app

