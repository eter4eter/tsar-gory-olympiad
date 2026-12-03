import hashlib
import hmac
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import Settings

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

COOKIE_NAME = "olympiad_master"


def master_cookie(settings: Settings) -> str:
    return hmac.new(settings.pin.encode(), b"master", hashlib.sha256).hexdigest()


def is_master(request: Request) -> bool:
    settings = request.app.state.settings
    return request.cookies.get(COOKIE_NAME) == master_cookie(settings)


class MasterAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if path.startswith("/master") and path != "/master/login" and not is_master(request):
            return RedirectResponse("/master/login", status_code=303)
        return await call_next(request)


router = APIRouter()


@router.get("/master/login")
async def login_form(request: Request):
    return templates.TemplateResponse(request, "master/login.html", {"error": None})


@router.post("/master/login")
async def login(request: Request):
    settings = request.app.state.settings
    form = await request.form()
    if form.get("pin") != settings.pin:
        raise HTTPException(status_code=403, detail="неверный PIN")
    response = RedirectResponse("/master", status_code=303)
    response.set_cookie(COOKIE_NAME, master_cookie(settings), httponly=True, samesite="lax")
    return response


@router.get("/master")
async def console(request: Request):
    return HTMLResponse("<h1>Пульт</h1>")
