from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.store.content import (
    create_contest,
    delete_contest,
    get_contest,
    list_contests,
    update_contest,
)
from app.store.events import create_event, list_events, update_event
from app.store.play import find_run
from app.web.config_forms import contest_view, parse_payload, parse_rubric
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


def _event(conn):
    events = list_events(conn)
    if not events:
        raise HTTPException(status_code=404, detail="нет событий")
    return events[-1]


def _int_field(form, name: str, default: int = 0) -> int:
    try:
        return int(form.get(name) or default)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{name} — целое число") from None


@router.get("/master/contests")
async def contests_page(request: Request, conn: Conn):
    event = _event(conn)
    contests = list_contests(conn, event.id)
    return templates.TemplateResponse(
        request,
        "master/contests.html",
        {"request": request, "event": event, "views": [contest_view(c) for c in contests]},
    )


@router.post("/master/contests")
async def contests_create(request: Request, conn: Conn):
    event = _event(conn)
    form = await request.form()
    title = str(form.get("title") or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="нужно название конкурса")
    create_contest(
        conn,
        event.id,
        _int_field(form, "round_no", 1),
        _int_field(form, "order_no", 1),
        str(form.get("kind") or "free_text"),
        title,
        _int_field(form, "work_seconds"),
        _int_field(form, "contest_seconds"),
    )
    return RedirectResponse("/master/contests", status_code=303)


@router.post("/master/contests/{contest_id}")
async def contests_update(contest_id: str, request: Request, conn: Conn):
    contest = get_contest(conn, contest_id)
    if contest is None:
        raise HTTPException(status_code=404, detail="конкурс не найден")
    form = await request.form()
    fields = {}
    if "title" in form:
        title = str(form.get("title") or "").strip()
        if not title:
            raise HTTPException(status_code=400, detail="нужно название конкурса")
        fields["title"] = title
    for name in ("work_seconds", "contest_seconds", "round_no", "order_no"):
        if name in form:
            fields[name] = _int_field(form, name)
    try:
        fields["rubric"] = parse_rubric(contest.kind, form, contest.rubric)
        fields["payload"] = parse_payload(form, contest.payload)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    update_contest(conn, contest_id, **fields)
    return RedirectResponse("/master/contests", status_code=303)


@router.post("/master/contests/{contest_id}/delete")
async def contests_delete(contest_id: str, conn: Conn):
    contest = get_contest(conn, contest_id)
    if contest is None:
        raise HTTPException(status_code=404, detail="конкурс не найден")
    if find_run(conn, contest.event_id) is not None:
        raise HTTPException(status_code=409, detail="партия уже начата")
    delete_contest(conn, contest_id)
    return RedirectResponse("/master/contests", status_code=303)
