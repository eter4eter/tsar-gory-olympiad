import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, Response

from app.domain.audio import audio_state
from app.domain.export import results_csv, results_rows
from app.store.content import get_contest
from app.store.events import list_events
from app.store.play import audit, find_run, freeze, save_run, set_computed, unfreeze
from app.store.settings import get_audio_setting
from app.web.broadcast import broadcast
from app.web.deps import Conn
from app.web.grading import compute_scores
from app.web.quiz_flow import convert_quiz_scores

router = APIRouter()

AUTO_KINDS = ("multi_choice3", "single_choice")


def _contest(conn, contest_id: str):
    contest = get_contest(conn, contest_id)
    if contest is None:
        raise HTTPException(status_code=404, detail="конкурс не найден")
    return contest


def _run(conn, contest):
    run = find_run(conn, contest.event_id)
    if run is None:
        raise HTTPException(status_code=404, detail="партия не начата")
    return run


@router.post("/master/contest/{contest_id}/confirm")
async def confirm(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = _run(conn, contest)
    freeze(conn, run.id, contest.id, time.time())
    audit(conn, run.id, "master", "results_confirm", {"contest_id": contest.id})
    broadcast(request.app, conn, run)
    return RedirectResponse("/master", status_code=303)


@router.post("/master/contest/{contest_id}/recalc")
async def recalc(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = _run(conn, contest)
    unfreeze(conn, run.id, contest.id)
    if contest.kind in AUTO_KINDS:
        compute_scores(conn, run, contest)
    elif contest.kind == "quiz_board" and run.state.get("quiz_raw"):
        for team_id, points in run.state["quiz_raw"].items():
            set_computed(conn, run.id, contest.id, team_id, points, time.time())
        convert_quiz_scores(conn, run, contest)
    freeze(conn, run.id, contest.id, time.time())
    audit(conn, run.id, "master", "results_recalc", {"contest_id": contest.id, "kind": contest.kind})
    broadcast(request.app, conn, run)
    return RedirectResponse("/master", status_code=303)


@router.get("/master/results.csv")
async def results_file(conn: Conn):
    events = list_events(conn)
    if not events:
        raise HTTPException(status_code=404, detail="нет событий")
    run = find_run(conn, events[-1].id)
    if run is None:
        raise HTTPException(status_code=404, detail="партия не начата")
    body = "\ufeff" + results_csv(results_rows(conn, run))
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="results.csv"'},
    )


@router.post("/master/final")
async def final(request: Request, conn: Conn):
    events = list_events(conn)
    if not events:
        raise HTTPException(status_code=404, detail="нет событий")
    run = find_run(conn, events[-1].id)
    if run is None:
        raise HTTPException(status_code=404, detail="партия не начата")
    run.state["phase"] = "final"
    run.state["sound"] = audio_state(
        get_audio_setting(conn, "final_audio"), "final", time.time()
    )
    save_run(conn, run)
    audit(conn, run.id, "master", "olympiad_final", {})
    broadcast(request.app, conn, run)
    return RedirectResponse("/master", status_code=303)


SCENES = ("rules", "results", "round_results")
SCENE_AUDIO = {
    "results": "results_audio",
    "round_results": "round_results_audio",
}


@router.post("/master/scene")
async def scene(request: Request, conn: Conn):
    events = list_events(conn)
    if not events:
        raise HTTPException(status_code=404, detail="нет событий")
    run = find_run(conn, events[-1].id)
    if run is None:
        raise HTTPException(status_code=404, detail="партия не начата")
    form = await request.form()
    phase = str(form.get("phase") or "")
    if phase not in SCENES:
        raise HTTPException(status_code=400, detail="неизвестная сцена")
    run.state["phase"] = phase
    if phase in SCENE_AUDIO:
        srcs = get_audio_setting(conn, SCENE_AUDIO[phase])
        if phase == "results" and run.state.get("contest_id"):
            contest = get_contest(conn, run.state["contest_id"])
            if contest is not None:
                srcs = (contest.payload or {}).get("results_audio") or srcs
        run.state["sound"] = audio_state(srcs, phase, time.time())
    save_run(conn, run)
    audit(conn, run.id, "master", "scene", {"phase": phase})
    broadcast(request.app, conn, run)
    return RedirectResponse("/master", status_code=303)
