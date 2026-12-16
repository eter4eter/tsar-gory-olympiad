from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse

from app.domain.audio import audio_state, quiz_button_audio
from app.domain.media import media_items
from app.domain.quiz import judge, judge_partial, tick
from app.domain.scoring import MANUAL_RUBRICS, hint_count
from app.store.content import (
    get_contest,
    get_task,
    list_contests,
    list_tasks,
)
from app.store.events import list_events
from app.store.play import (
    audit,
    extend,
    find_run,
    list_attempts,
    open_contest,
    pause,
    reset_run,
    resume,
    save_run,
    score_for,
    set_override,
    start_run,
)
from app.store.settings import get_audio_setting
from app.store.teams import (
    create_team,
    delete_team,
    get_team,
    list_teams,
    reorder_teams,
    update_team,
)
from app.web.broadcast import broadcast, broadcast_idle
from app.web.contest_flow import close_and_score, start_contest_runtime
from app.web.deps import Conn
from app.web.quiz_flow import (
    apply_outcome,
    load_quiz,
    store_pending_quiz,
    store_quiz,
)
from app.web.templating import templates
from app.web.video_flow import (
    current_task,
    load_video,
    open_answers,
    reveal,
)
from app.web.views import review_version, snapshot, totals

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
    team_totals = totals(conn, run) if run else {}
    teams = list_teams(conn, event.id) if event else []
    teams.sort(key=lambda team: team_totals.get(team.id, 0), reverse=True)
    context = {
        "request": request,
        "event": event,
        "run": run,
        "contests": list_contests(conn, event.id) if event else [],
        "current_contest": (
            get_contest(conn, run.state.get("contest_id") or "") if run else None
        ),
        "teams": teams,
        "totals": team_totals,
    }
    return templates.TemplateResponse(request, "master/console.html", context)


@router.post("/master/olympiad/start")
async def olympiad_start(request: Request, conn: Conn):
    event = _event(conn)
    run = find_run(conn, event.id)
    if run is not None and run.state.get("phase") not in (None, "idle"):
        raise HTTPException(status_code=409, detail="олимпиада уже начата")
    if run is None:
        run = start_run(conn, event.id)
    active = run.state.get("audio")
    if active and active.get("stage") == "start":
        return _back()
    srcs = get_audio_setting(conn, "start_audio")
    now = time.time()
    if srcs:
        run.state["phase"] = "idle"
        run.state["contest_id"] = None
        run.state["audio"] = audio_state(srcs, "start", now)
        run.state["sound"] = None
        save_run(conn, run)
    audit(conn, run.id, "master", "olympiad_start", {"audio": bool(srcs)})
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/run/reset")
async def run_reset(request: Request, conn: Conn):
    run = _active_run(conn)
    reset_run(conn, run)
    broadcast_idle(request.app)
    return _back()


@router.post("/master/contest/{contest_id}/open")
async def open_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    if contest.kind == "video_question" and len(list_tasks(conn, contest.id)) != 1:
        raise HTTPException(
            status_code=400, detail="в видео-конкурсе должно быть ровно одно задание"
        )
    run = find_run(conn, contest.event_id) or start_run(conn, contest.event_id)
    teams = [team.id for team in list_teams(conn, contest.event_id)]
    now = time.time()
    try:
        open_contest(conn, run, contest, teams, now=now)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    start_contest_runtime(conn, run, contest, now)
    audit(conn, run.id, "master", "contest_open", {"contest_id": contest.id})
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/contest/{contest_id}/close")
async def close_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = close_and_score(conn, _run(conn, contest.event_id), contest, now=time.time())
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/contest/{contest_id}/pause")
async def pause_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    now = time.time()
    run = pause(conn, _run(conn, contest.event_id), now=now)
    if run.state.get("paused_remaining") is not None:
        run.state["sound"] = audio_state(
            get_audio_setting(conn, "pause_audio"), "pause", now
        )
        save_run(conn, run)
        audit(conn, run.id, "master", "contest_pause", {"contest_id": contest.id})
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/contest/{contest_id}/resume")
async def resume_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = _run(conn, contest.event_id)
    was_paused = run.state.get("paused_remaining") is not None
    now = time.time()
    run = resume(conn, run, now=now)
    if was_paused:
        run.state["sound"] = audio_state(
            get_audio_setting(conn, "resume_audio"), "resume", now
        )
        save_run(conn, run)
        audit(conn, run.id, "master", "contest_resume", {"contest_id": contest.id})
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
    audit(
        conn,
        run.id,
        "master",
        "contest_extend",
        {"contest_id": contest.id, "seconds": seconds, "team_id": team_id},
    )
    broadcast(request.app, conn, run)
    return _back()


@router.get("/master/events")
async def master_events(request: Request, conn: Conn):
    events = list_events(conn)
    event = events[-1] if events else None
    run = find_run(conn, event.id) if event else None
    initial = (
        snapshot(conn, run, "master")
        if run is not None
        else {
            "phase": "idle",
            "server_now": time.time(),
            "work_remaining": 0,
        }
    )
    return StreamingResponse(
        request.app.state.hub.stream("master", initial), media_type="text/event-stream"
    )


def _answer_text(answer: dict | None) -> str:
    if not answer:
        return "—"
    if "selected" in answer:
        selected = answer["selected"]
        if isinstance(selected, list):
            return ", ".join(selected) or "—"
        return str(selected or "—")
    return str(answer.get("text") or "—")


def _correct_text(contest, task) -> str:
    if task is None:
        return "—"
    if contest.kind == "multi_choice3":
        return ", ".join(task.answer.get("correct") or []) or "—"
    if contest.kind == "single_choice":
        return str(task.answer.get("correct") or "—")
    if contest.kind == "free_text":
        return str(task.answer.get("reference") or "—")
    if contest.kind == "video_question":
        return str(task.answer.get("reference") or "—")
    return "—"


@router.get("/master/contest/{contest_id}/review")
async def review(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = _run(conn, contest.event_id)
    names = {team.id: team.name for team in list_teams(conn, contest.event_id)}
    rows = []
    for attempt in list_attempts(conn, run.id, contest.id):
        task = get_task(conn, attempt["task_id"])
        score = score_for(conn, run.id, contest.id, attempt["team_id"]) or {
            "computed": 0,
            "override": None,
            "reason": None,
        }
        answer = attempt["answer"] or {}
        texts = (task.payload.get("hints") or []) if task else []
        hints = [
            texts[index]
            for index in answer.get("hints") or []
            if isinstance(index, int) and not isinstance(index, bool) and 0 <= index < len(texts)
        ]
        base = score["override"] if score["override"] is not None else score["computed"]
        rows.append(
            {
                "team_id": attempt["team_id"],
                "team_name": names.get(attempt["team_id"], attempt["team_id"]),
                "answer": _answer_text(attempt["answer"]),
                "correct": _correct_text(contest, task),
                "computed": score["computed"],
                "override": score["override"],
                "reason": score["reason"],
                "hints": hints,
                "base": base,
                "effective": base - hint_count(answer),
            }
        )
    allowed = contest.rubric.get("allowed") or MANUAL_RUBRICS.get(contest.kind, [])
    if contest.kind in MANUAL_RUBRICS:
        allowed = list(range(max(allowed) + 1))
    context = {
        "request": request,
        "contest": contest,
        "run": run,
        "rows": rows,
        "allowed": allowed,
        "review_version": review_version(conn, run, contest.id),
    }
    if contest.kind == "quiz_board":
        quiz = load_quiz(run)
        current = get_task(conn, quiz.current) if quiz and quiz.current else None
        answering = (quiz.buzz or quiz.chooser) if quiz else None
        context |= {
            "quiz": quiz,
            "quiz_task": current,
            "quiz_media": media_items((current.payload or {}).get("media")) if current else [],
            "quiz_team": names.get(answering) if answering else None,
            "quiz_team_id": answering,
            "teams": list_teams(conn, contest.event_id),
            "quiz_questions": [
                {
                    "id": task.id,
                    "no": task.no,
                    "category": (task.payload or {}).get("category") or "",
                    "value": (task.payload or {}).get("value") or 10,
                    "question": (task.payload or {}).get("question") or "",
                    "answer_text": (task.payload or {}).get("answer_text") or "",
                    "media": (task.payload or {}).get("media") or [],
                }
                for task in list_tasks(conn, contest.id)
            ],
        }
    if contest.kind == "video_question":
        video = load_video(run)
        context |= {
            "video": video,
            "video_task": current_task(conn, video),
            "teams": list_teams(conn, contest.event_id),
        }
    return templates.TemplateResponse(request, "master/review.html", context)


@router.post("/master/score/{contest_id}/{team_id}")
async def put_score(request: Request, contest_id: str, team_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = _run(conn, contest.event_id)
    if get_team(conn, team_id) is None:
        raise HTTPException(status_code=404, detail="команда не найдена")
    form = await request.form()
    reason = str(form.get("reason") or "").strip()
    # if not reason:
    #     raise HTTPException(status_code=400, detail="нужна причина правки")
    try:
        value = int(form.get("value") or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="оценка — целое число") from None
    set_override(conn, run.id, contest.id, team_id, value, reason, time.time())
    audit(
        conn,
        run.id,
        "master",
        "score_override",
        {"contest_id": contest.id, "team_id": team_id, "value": value, "reason": reason},
    )
    broadcast(request.app, conn, run)
    return RedirectResponse(f"/master/contest/{contest.id}/review", status_code=303)


def _active_run(conn):
    events = list_events(conn)
    if not events:
        raise HTTPException(status_code=404, detail="нет событий")
    return _run(conn, events[-1].id)


def _active_quiz(conn, run):
    contest = get_contest(conn, run.state.get("contest_id") or "")
    if contest is None or contest.kind != "quiz_board":
        raise HTTPException(status_code=400, detail="идёт не «Свояк»")
    quiz = load_quiz(run)
    if quiz is None:
        raise HTTPException(status_code=409, detail="«Свояк» не начат")
    return contest, quiz


def _quiz_audio_active(run) -> bool:
    audio = run.state.get("audio")
    return bool(audio and audio.get("stage") == "quiz")


@router.post("/master/quiz/judge")
async def quiz_judge(request: Request, conn: Conn):
    run = _active_run(conn)
    if _quiz_audio_active(run):
        raise HTTPException(status_code=409, detail="звучит аудио")
    contest, quiz = _active_quiz(conn, run)
    form = await request.form()
    team_id = str(form.get("team_id") or "")
    mode = str(form.get("correct") or "")
    now = time.time()
    task = get_task(conn, quiz.current) if quiz.current else None
    value = int((task.payload or {}).get("value") or 0) if task else 0
    judged = False
    audio_srcs = []
    if quiz.phase in ("think", "answering"):
        judged = True
        if mode == "partial":
            try:
                points = int(str(form.get("manual") or ""))
            except ValueError:
                raise HTTPException(status_code=400, detail="балл — целое число") from None
            if points < 0 or points > value:
                raise HTTPException(
                    status_code=400, detail=f"балл от 0 до {value}"
                )
            quiz, outcome = judge_partial(quiz, team_id, points, now)
            audio_srcs = quiz_button_audio(contest.payload or {}, "partial")
            audit(
                conn,
                run.id,
                "master",
                "quiz_judge_partial",
                {"team_id": team_id, "points": points, "value": value},
            )
        else:
            quiz, outcome = judge(quiz, team_id, mode == "1", value, now)
            if mode == "1":
                audio_srcs = quiz_button_audio(contest.payload or {}, "correct")
            audit(
                conn,
                run.id,
                "master",
                "quiz_judge",
                {"team_id": team_id, "correct": mode == "1", "value": value},
            )
        apply_outcome(conn, run, contest, outcome, now)
    quiz = tick(quiz, now)
    if judged and mode == "0":
        run.state["audio"] = None
        run.state["quiz_wrong_pending"] = quiz.phase == "steal"
        store_quiz(run, quiz)
    elif judged and audio_srcs:
        audio = audio_state(audio_srcs, "quiz", now, contest.id)
        if audio:
            run.state["audio"] = audio
            run.state["quiz_wrong_pending"] = False
            store_pending_quiz(run, quiz)
        else:
            store_quiz(run, quiz)
    else:
        if judged:
            run.state["quiz_wrong_pending"] = False
        store_quiz(run, quiz)
    save_run(conn, run)
    broadcast(request.app, conn, run)
    return RedirectResponse(f"/master/contest/{contest.id}/review", status_code=303)


@router.post("/master/quiz/tick")
async def quiz_tick(request: Request, conn: Conn):
    run = _active_run(conn)
    if _quiz_audio_active(run):
        raise HTTPException(status_code=409, detail="звучит аудио")
    _, quiz = _active_quiz(conn, run)
    quiz = tick(quiz, time.time())
    if quiz.phase != "steal":
        run.state["quiz_wrong_pending"] = False
    store_quiz(run, quiz)
    save_run(conn, run)
    broadcast(request.app, conn, run)
    return _back()


def _active_video(conn, run):
    contest = get_contest(conn, run.state.get("contest_id") or "")
    if contest is None or contest.kind != "video_question":
        raise HTTPException(status_code=400, detail="идёт не видео-конкурс")
    return contest


@router.post("/master/video/open_answers")
async def video_open_answers(request: Request, conn: Conn):
    run = _active_run(conn)
    _active_video(conn, run)
    open_answers(run, time.time())
    save_run(conn, run)
    audit(conn, run.id, "master", "video_open_answers", {})
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/video/reveal")
async def video_reveal(request: Request, conn: Conn):
    run = _active_run(conn)
    contest = _active_video(conn, run)
    reveal(run)
    save_run(conn, run)
    audit(conn, run.id, "master", "video_reveal", {"contest_id": contest.id})
    broadcast(request.app, conn, run)
    return _back()


def _event(conn):
    events = list_events(conn)
    if not events:
        raise HTTPException(status_code=404, detail="нет событий")
    return events[-1]


@router.get("/master/teams")
async def teams_page(request: Request, conn: Conn):
    event = _event(conn)
    return templates.TemplateResponse(
        request,
        "master/teams.html",
        {"request": request, "event": event, "teams": list_teams(conn, event.id)},
    )


@router.post("/master/teams")
async def teams_create(request: Request, conn: Conn):
    event = _event(conn)
    form = await request.form()
    name = str(form.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="нужно название команды")
    create_team(
        conn,
        event.id,
        name,
        faculty=str(form.get("faculty") or ""),
        color=str(form.get("color") or "#888888"),
        machine_ip=str(form.get("machine_ip") or "") or None,
    )
    return RedirectResponse("/master/teams", status_code=303)


@router.post("/master/teams/reorder")
async def teams_reorder(request: Request, conn: Conn):
    event = _event(conn)
    form = await request.form()
    order = [part.strip() for part in str(form.get("order") or "").split(",") if part.strip()]
    reorder_teams(conn, event.id, order)
    return RedirectResponse("/master/teams", status_code=303)


@router.post("/master/teams/{team_id}")
async def teams_update(team_id: str, request: Request, conn: Conn):
    if get_team(conn, team_id) is None:
        raise HTTPException(status_code=404, detail="команда не найдена")
    form = await request.form()
    fields = {}
    for name in ("name", "faculty", "color"):
        if name in form:
            fields[name] = str(form.get(name) or "")
    if "machine_ip" in form:
        fields["machine_ip"] = str(form.get("machine_ip") or "") or None
    if fields.get("name") == "":
        raise HTTPException(status_code=400, detail="нужно название команды")
    update_team(conn, team_id, **fields)
    return RedirectResponse("/master/teams", status_code=303)


@router.post("/master/teams/{team_id}/delete")
async def teams_delete(team_id: str, conn: Conn):
    team = get_team(conn, team_id)
    if team is None:
        raise HTTPException(status_code=404, detail="команда не найдена")
    if find_run(conn, team.event_id) is not None:
        raise HTTPException(status_code=409, detail="партия уже начата")
    delete_team(conn, team_id)
    return RedirectResponse("/master/teams", status_code=303)


@router.post("/master/voice/play")
async def voice_play(request: Request, conn: Conn):
    run = _active_run(conn)
    contest = get_contest(conn, run.state.get("contest_id") or "")
    form = await request.form()
    line_id = str(form.get("line_id") or "")
    lines = ((contest.payload or {}).get("voice") if contest else None) or []
    line = next((item for item in lines if item.get("id") == line_id), None)
    if line is None:
        raise HTTPException(status_code=404, detail="реплика не найдена")
    run.state["voice"] = {
        "line_id": line_id,
        "src": line.get("src"),
        "text": line.get("text"),
        "started_at": time.time(),
    }
    save_run(conn, run)
    audit(conn, run.id, "master", "voice_play", {"line_id": line_id})
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/voice/stop")
async def voice_stop(request: Request, conn: Conn):
    run = _active_run(conn)
    run.state["voice"] = None
    save_run(conn, run)
    audit(conn, run.id, "master", "voice_stop", {})
    broadcast(request.app, conn, run)
    return _back()
