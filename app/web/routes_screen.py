import time
from typing import Annotated

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.store.content import get_contest
from app.store.events import list_events
from app.store.play import audit, find_run
from app.web.broadcast import broadcast
from app.web.contest_flow import finish_audio_stage
from app.web.deps import Conn
from app.web.templating import templates
from app.web.views import snapshot

router = APIRouter()

EMPTY_STATE = {
    "phase": "idle",
    "teams": [],
    "contest": None,
    "slides": None,
    "slides_index": 0,
    "slides_count": 0,
    "work_remaining": 0,
}


@router.get("/screen")
async def screen(request: Request, conn: Conn):
    events = list_events(conn)
    event = events[-1] if events else None
    run = find_run(conn, event.id) if event else None
    if run is None:
        state = EMPTY_STATE | {"server_now": time.time()}
    else:
        state = snapshot(conn, run, "screen")
    return templates.TemplateResponse(
        request, "screen/base.html", {"request": request, "event": event, "state": state}
    )


@router.get("/screen/events")
async def screen_events(request: Request):
    return StreamingResponse(
        request.app.state.hub.stream("screen"), media_type="text/event-stream"
    )


@router.post("/screen/audio/finished")
async def audio_finished(
    request: Request,
    payload: Annotated[dict, Body()],
    conn: Conn,
):
    events = list_events(conn)
    event = events[-1] if events else None
    run = find_run(conn, event.id) if event else None
    if run is None:
        raise HTTPException(status_code=404, detail="партия не начата")
    audio = run.state.get("audio")
    if not audio:
        return {"ok": True}
    key = str(payload.get("key") or "")
    if key and audio.get("key") and key != audio.get("key"):
        return {"ok": True}
    stage = str(payload.get("stage") or audio.get("stage") or "intro")
    if audio.get("stage") and stage != audio.get("stage"):
        return {"ok": True}
    contest = None
    if stage in ("intro", "outro", "quiz"):
        expected = audio.get("contest_id") or run.state.get("contest_id") or ""
        contest = get_contest(conn, expected) if expected else None
        contest_id = str(payload.get("contest_id") or "")
        if contest is None or (contest_id and contest.id != contest_id):
            raise HTTPException(status_code=409, detail="аудио другого конкурса")
    run = finish_audio_stage(conn, run, contest, time.time())
    audit(
        conn,
        run.id,
        "screen",
        "contest_audio_finished",
        {"contest_id": contest.id if contest else None, "stage": stage, "key": audio.get("key")},
    )
    broadcast(request.app, conn, run)
    return {"ok": True}
