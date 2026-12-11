from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import Settings, load_settings
from app.db import init_db
from app.web.auth import MasterAuthMiddleware
from app.web.auth import router as auth_router
from app.web.hub import Hub
from app.web.routes_config import router as config_router
from app.web.routes_master import router as master_router
from app.web.routes_results import router as results_router
from app.web.routes_screen import router as screen_router
from app.web.routes_team import router as team_router
from app.web.templating import templates

STATIC_DIR = Path(__file__).with_name("static")


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or load_settings()
    app = FastAPI(title="Олимпиада")
    app.state.settings = resolved
    app.state.hub = Hub()
    init_db(resolved.db_path)

    app.add_middleware(MasterAuthMiddleware)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    resolved.media_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media", StaticFiles(directory=resolved.media_dir), name="media")
    app.include_router(auth_router)
    app.include_router(team_router)
    app.include_router(master_router)
    app.include_router(config_router)
    app.include_router(results_router)
    app.include_router(screen_router)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if request.url.path.startswith("/master") and request.url.path != "/master/media":
            return templates.TemplateResponse(
                request,
                "master/error.html",
                {"request": request, "status": exc.status_code, "detail": exc.detail},
                status_code=exc.status_code,
            )
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    @app.get("/api/health")
    async def health() -> dict[str, bool]:
        return {"ok": True}

    return app


app = create_app()
