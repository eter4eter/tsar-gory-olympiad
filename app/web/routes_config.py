from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.store.events import create_event, list_events, update_event
from app.web.deps import Conn
from app.web.templating import templates

router = APIRouter()

Name = Annotated[str, Form()]
Date = Annotated[str, Form()]


def _events(conn):
    rows = list_events(conn)
    return rows[-1] if rows else None


def _iso_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise HTTPException(status_code=400, detail="дата — ГГГГ-ММ-ДД") from None


def _checked(name: str, value: str) -> tuple[str, str]:
    name = name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="название обязательно")
    return name, _iso_date(value.strip())


def _back() -> RedirectResponse:
    return RedirectResponse("/master/event", status_code=303)


@router.get("/master/event")
async def event_page(request: Request, conn: Conn):
    return templates.TemplateResponse(
        request, "master/event.html", {"request": request, "event": _events(conn)}
    )


@router.post("/master/event")
async def event_create(conn: Conn, name: Name, date: Date):
    if list_events(conn):
        raise HTTPException(status_code=409, detail="олимпиада уже заведена — правьте текущую")
    clean_name, clean_date = _checked(name, date)
    create_event(conn, clean_name, clean_date)
    return _back()


@router.post("/master/event/{event_id}")
async def event_update(event_id: str, conn: Conn, name: Name, date: Date):
    if not any(event.id == event_id for event in list_events(conn)):
        raise HTTPException(status_code=404, detail="олимпиада не найдена")
    clean_name, clean_date = _checked(name, date)
    update_event(conn, event_id, clean_name, clean_date)
    return _back()
