from fastapi import FastAPI

from app.config import Settings, load_settings
from app.db import init_db
from app.web.auth import MasterAuthMiddleware
from app.web.auth import router as auth_router


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or load_settings()
    app = FastAPI(title="Олимпиада")
    app.state.settings = resolved
    init_db(resolved.db_path)

    app.add_middleware(MasterAuthMiddleware)
    app.include_router(auth_router)

    @app.get("/api/health")
    async def health() -> dict[str, bool]:
        return {"ok": True}

    return app


app = create_app()
