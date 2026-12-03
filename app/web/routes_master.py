import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse

from app.domain.timer import remaining
from app.store.content import get_contest, list_contests
from app.store.events import list_events
from app.store.play import (
    close_contest,
    extend,
    find_run,
    open_contest,
    pause,
    resume,
    start_run,
    team_deadline,
)
from app.store.teams import list_teams
from app.web.broadcast import broadcast
from app.web.deps import Conn
from app.web.templating import templates

router = APIRouter()


def _contest(conn, contest_id: str):
    contest = get_contest(conn, contest_id)
    if contest is None:
        raise HTTPException(status_code=404, detail="конкурс не найден")
    return contest


def _run(conn, event_id: str):
    run = find_run(conn, event_id)
    if run is None:
        raise HTTPException(status_code=404, detail="партия не начата")
    return run


def _back() -> RedirectResponse:
    return RedirectResponse("/master", status_code=303)


@router.get("/master")
async def console(request: Request, conn: Conn):
    events = list_events(conn)
    event = events[-1] if events else None
    run = find_run(conn, event.id) if event else None
    now = time.time()
    context = {
        "request": request,
        "event": event,
        "run": run,
        "contests": list_contests(conn, event.id) if event else [],
        "teams": list_teams(conn, event.id) if event else [],
        "now": now,
        "work_remaining": remaining(run.state.get("work_deadline"), now) if run else 0,
        "contest_remaining": remaining(run.state.get("contest_deadline"), now) if run else 0,
        "deadlines": (
            {team.id: team_deadline(run, team.id) for team in list_teams(conn, event.id)}
            if run
            else {}
        ),
    }
    return templates.TemplateResponse(request, "master/console.html", context)


@router.post("/master/contest/{contest_id}/open")
async def open_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = find_run(conn, contest.event_id) or start_run(conn, contest.event_id)
    teams = [team.id for team in list_teams(conn, contest.event_id)]
    open_contest(conn, run, contest, teams, now=time.time())
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/contest/{contest_id}/close")
async def close_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = close_contest(conn, _run(conn, contest.event_id), now=time.time())
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/contest/{contest_id}/pause")
async def pause_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = pause(conn, _run(conn, contest.event_id), now=time.time())
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/contest/{contest_id}/resume")
async def resume_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = resume(conn, _run(conn, contest.event_id), now=time.time())
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/contest/{contest_id}/extend")
async def extend_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = _run(conn, contest.event_id)
    form = await request.form()
    seconds = int(form.get("seconds") or 0)
    team_id = form.get("team_id") or None
    extend(conn, run, seconds, team_id=team_id, now=time.time())
    broadcast(request.app, conn, run)
    return _back()


@router.get("/master/events")
async def master_events(request: Request):
    return StreamingResponse(request.app.state.hub.stream("master"), media_type="text/event-stream")
