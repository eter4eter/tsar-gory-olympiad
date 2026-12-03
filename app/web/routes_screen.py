import time

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.store.events import list_events
from app.store.play import find_run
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
    "contest_remaining": 0,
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
