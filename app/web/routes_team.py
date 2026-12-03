import time
from typing import Annotated

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.domain.timer import remaining
from app.store.content import get_contest, get_task
from app.store.play import (
    attempt_for,
    find_run,
    save_draft,
    submit,
    team_deadline,
)
from app.store.teams import team_by_code, team_by_machine_ip
from app.web.deps import Conn
from app.web.templating import templates
from app.web.views import totals

router = APIRouter()


def _team(conn, code: str):
    team = team_by_code(conn, code)
    if team is None:
        raise HTTPException(status_code=404, detail="команда не найдена")
    return team


def _context(conn, request: Request, team) -> dict:
    run = find_run(conn, team.event_id)
    context = {
        "request": request,
        "team": team,
        "total": totals(conn, run).get(team.id, 0) if run else 0,
    }
    return context


def _page(request: Request, conn, team):
    context = _context(conn, request, team)
    run = find_run(conn, team.event_id)
    if run is None or run.state.get("phase") in (None, "idle"):
        return templates.TemplateResponse(
            request, "team/wait.html", context | {"message": "Ждём начала олимпиады"}
        )
    if run.state.get("phase") not in ("work",):
        return templates.TemplateResponse(
            request, "team/done.html", context | {"message": "Ответ сохранён"}
        )
    contest = get_contest(conn, run.state["contest_id"])
    attempt = attempt_for(conn, run.id, contest.id, team.id)
    task = get_task(conn, attempt["task_id"]) if attempt else None
    deadline = team_deadline(run, team.id)
    context |= {
        "contest": contest,
        "task": task,
        "selected": (attempt["answer"] or {}).get("selected") or [],
        "text": (attempt["answer"] or {}).get("text") or "",
        "submitted": attempt["submitted"] if attempt else False,
        "deadline": deadline,
        "server_now": time.time(),
        "remaining": remaining(deadline, time.time()),
    }
    if contest.kind == "multi_choice3":
        return templates.TemplateResponse(request, "team/task_multi.html", context)
    if contest.kind == "free_text":
        return templates.TemplateResponse(request, "team/task_text.html", context)
    if contest.kind == "single_choice":
        return templates.TemplateResponse(request, "team/task_single.html", context)
    return templates.TemplateResponse(
        request, "team/wait.html", context | {"message": "Скоро здесь появится задание"}
    )


@router.get("/team/{code}")
async def team_page(request: Request, code: str, conn: Conn):
    return _page(request, conn, _team(conn, code))


@router.get("/team")
async def team_by_ip(request: Request, conn: Conn):
    host = request.client.host if request.client else ""
    team = team_by_machine_ip(conn, host)
    if team is None:
        raise HTTPException(status_code=404, detail="машина не привязана к команде")
    return _page(request, conn, team)


@router.get("/team/{code}/events")
async def team_events(request: Request, code: str, conn: Conn):
    team = _team(conn, code)
    hub = request.app.state.hub
    return StreamingResponse(hub.stream(f"team:{team.id}"), media_type="text/event-stream")


def _open_contest(conn, team):
    run = find_run(conn, team.event_id)
    if run is None or run.state.get("phase") != "work":
        raise HTTPException(status_code=409, detail="приём ответов закрыт")
    contest = get_contest(conn, run.state["contest_id"])
    attempt = attempt_for(conn, run.id, contest.id, team.id)
    if attempt is None:
        raise HTTPException(status_code=409, detail="задание ещё не выдано")
    return run, contest, attempt


@router.post("/team/{code}/answer")
async def team_answer(
    code: str,
    payload: Annotated[dict, Body()],
    conn: Conn,
):
    team = _team(conn, code)
    run, contest, attempt = _open_contest(conn, team)
    now = time.time()
    deadline = team_deadline(run, team.id)
    if deadline is not None and now > deadline:
        raise HTTPException(status_code=409, detail="время вышло")
    if contest.kind == "multi_choice3":
        selected = payload.get("selected") or []
        if len(selected) > 3:
            raise HTTPException(status_code=400, detail="не больше трёх вариантов")
        answer = {"selected": selected}
    elif contest.kind == "single_choice":
        answer = {"selected": payload.get("selected")}
    elif contest.kind == "free_text":
        answer = {"text": str(payload.get("text") or "")}
    else:
        raise HTTPException(status_code=400, detail="конкурс не принимает ответы")
    save_draft(conn, run, contest.id, team.id, attempt["task_id"], answer, now)
    return {"ok": True}


@router.post("/team/{code}/finish")
async def team_finish(code: str, conn: Conn):
    team = _team(conn, code)
    run, contest, attempt = _open_contest(conn, team)
    now = time.time()
    answer = attempt["answer"] or {}
    if contest.kind == "multi_choice3" and not answer.get("selected"):
        raise HTTPException(status_code=400, detail="ничего не выбрано")
    if not submit(conn, run, contest.id, team.id, attempt["task_id"], answer, now):
        raise HTTPException(status_code=409, detail="время вышло")
    return {"ok": True}
