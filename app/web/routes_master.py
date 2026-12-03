import json
import time
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse

from app.domain.quiz import judge, tick
from app.domain.scoring import MANUAL_RUBRICS
from app.domain.timer import remaining
from app.store.content import (
    create_contest,
    create_task,
    delete_contest,
    delete_task,
    get_contest,
    get_task,
    list_contests,
    list_tasks,
    update_contest,
    update_task,
)
from app.store.events import list_events
from app.store.play import (
    audit,
    close_contest,
    extend,
    find_run,
    is_frozen,
    list_attempts,
    open_contest,
    pause,
    resume,
    save_run,
    score_for,
    set_override,
    start_run,
    team_deadline,
)
from app.store.teams import (
    create_team,
    delete_team,
    get_team,
    list_teams,
    reorder_teams,
    update_team,
)
from app.web.broadcast import broadcast
from app.web.deps import Conn
from app.web.grading import compute_scores
from app.web.media import save_upload
from app.web.quiz_flow import (
    apply_outcome,
    convert_quiz_scores,
    load_quiz,
    start_quiz_for,
    store_quiz,
)
from app.web.templating import templates
from app.web.video_flow import (
    current_task,
    current_team,
    load_video,
    open_answers,
    reveal,
    start_video_for,
)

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
    try:
        open_contest(conn, run, contest, teams, now=time.time())
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    if contest.kind == "quiz_board":
        start_quiz_for(conn, run, contest, now=time.time())
        save_run(conn, run)
    if contest.kind == "video_question":
        start_video_for(conn, run, contest, now=time.time())
        save_run(conn, run)
    audit(conn, run.id, "master", "contest_open", {"contest_id": contest.id})
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/contest/{contest_id}/close")
async def close_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = close_contest(conn, _run(conn, contest.event_id), now=time.time())
    if not is_frozen(conn, run.id, contest.id):
        if contest.kind in ("multi_choice3", "single_choice"):
            compute_scores(conn, run, contest)
        if contest.kind == "quiz_board" and not run.state.get("quiz_converted"):
            convert_quiz_scores(conn, run, contest)
            save_run(conn, run)
    audit(conn, run.id, "master", "contest_close", {"contest_id": contest.id})
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/contest/{contest_id}/pause")
async def pause_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = pause(conn, _run(conn, contest.event_id), now=time.time())
    audit(conn, run.id, "master", "contest_pause", {"contest_id": contest.id})
    broadcast(request.app, conn, run)
    return _back()


@router.post("/master/contest/{contest_id}/resume")
async def resume_route(request: Request, contest_id: str, conn: Conn):
    contest = _contest(conn, contest_id)
    run = resume(conn, _run(conn, contest.event_id), now=time.time())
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
async def master_events(request: Request):
    return StreamingResponse(request.app.state.hub.stream("master"), media_type="text/event-stream")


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
        rows.append(
            {
                "team_id": attempt["team_id"],
                "team_name": names.get(attempt["team_id"], attempt["team_id"]),
                "answer": _answer_text(attempt["answer"]),
                "correct": _correct_text(contest, task),
                "computed": score["computed"],
                "override": score["override"],
                "reason": score["reason"],
            }
        )
    allowed = contest.rubric.get("allowed") or MANUAL_RUBRICS.get(contest.kind, [])
    context = {
        "request": request,
        "contest": contest,
        "run": run,
        "rows": rows,
        "allowed": allowed,
    }
    if contest.kind == "quiz_board":
        quiz = load_quiz(run)
        current = get_task(conn, quiz.current) if quiz and quiz.current else None
        answering = (quiz.buzz or quiz.chooser) if quiz else None
        context |= {
            "quiz": quiz,
            "quiz_task": current,
            "quiz_team": names.get(answering) if answering else None,
            "quiz_team_id": answering,
            "teams": list_teams(conn, contest.event_id),
        }
    if contest.kind == "video_question":
        video = load_video(run)
        team_id = current_team(video)
        context |= {
            "video": video,
            "video_task": current_task(conn, run, contest, video),
            "video_team": names.get(team_id),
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
    if not reason:
        raise HTTPException(status_code=400, detail="нужна причина правки")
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


@router.post("/master/quiz/judge")
async def quiz_judge(request: Request, conn: Conn):
    run = _active_run(conn)
    contest, quiz = _active_quiz(conn, run)
    form = await request.form()
    team_id = str(form.get("team_id") or "")
    correct = str(form.get("correct") or "") == "1"
    now = time.time()
    task = get_task(conn, quiz.current) if quiz.current else None
    value = int((task.payload or {}).get("value") or 0) if task else 0
    if quiz.phase in ("think", "answering"):
        quiz, outcome = judge(quiz, team_id, correct, value, now)
        apply_outcome(conn, run, contest, outcome, now)
        audit(
            conn,
            run.id,
            "master",
            "quiz_judge",
            {"team_id": team_id, "correct": correct, "value": value},
        )
    quiz = tick(quiz, now)
    store_quiz(run, quiz)
    save_run(conn, run)
    broadcast(request.app, conn, run)
    return RedirectResponse(f"/master/contest/{contest.id}/review", status_code=303)


@router.post("/master/quiz/tick")
async def quiz_tick(request: Request, conn: Conn):
    run = _active_run(conn)
    _, quiz = _active_quiz(conn, run)
    store_quiz(run, tick(quiz, time.time()))
    save_run(conn, run)
    broadcast(request.app, conn, run)
    return _back()


def _active_video(conn, run):
    contest = get_contest(conn, run.state.get("contest_id") or "")
    if contest is None or contest.kind != "video_question":
        raise HTTPException(status_code=400, detail="идёт не видео-конкурс")
    return contest


@router.post("/master/video/next")
async def video_next(request: Request, conn: Conn):
    run = _active_run(conn)
    _active_video(conn, run)
    video = load_video(run)
    video["index"] = min(video.get("index", -1) + 1, len(video.get("order") or []))
    video["revealed"] = False
    video["answers_deadline"] = None
    save_run(conn, run)
    audit(conn, run.id, "master", "video_next", {"index": video["index"]})
    broadcast(request.app, conn, run)
    return _back()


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
    reveal(conn, run, contest)
    save_run(conn, run)
    audit(conn, run.id, "master", "video_reveal", {"contest_id": contest.id})
    broadcast(request.app, conn, run)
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


@router.get("/master/contests")
async def contests_page(request: Request, conn: Conn):
    event = _event(conn)
    return templates.TemplateResponse(
        request,
        "master/contests.html",
        {"request": request, "event": event, "contests": list_contests(conn, event.id)},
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
    if get_contest(conn, contest_id) is None:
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
    if "rubric" in form:
        raw = str(form.get("rubric") or "").strip()
        if raw:
            try:
                rubric = json.loads(raw)
            except json.JSONDecodeError:
                raise HTTPException(status_code=400, detail="рубрика — некорректный JSON") from None
            if not isinstance(rubric, dict):
                raise HTTPException(status_code=400, detail="рубрика должна быть объектом")
            fields["rubric"] = rubric
        else:
            fields["rubric"] = {}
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


@router.post("/master/media")
async def media_upload(
    request: Request,
    file: Annotated[UploadFile, File()],
):
    return save_upload(file, request.app.state.settings.media_dir)


def _json_object(form, name: str) -> dict:
    raw = form.get(name)
    if raw is None:
        raise HTTPException(status_code=400, detail=f"{name} — обязательное поле")
    try:
        value = json.loads(str(raw))
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail=f"{name} — некорректный JSON") from None
    if not isinstance(value, dict):
        raise HTTPException(status_code=400, detail=f"{name} должен быть объектом")
    return value


def _validate_task(kind: str, payload: dict, answer: dict) -> None:
    if kind == "multi_choice3":
        if not isinstance(payload.get("statements", []), list) or not isinstance(
            answer.get("correct", []), list
        ):
            raise HTTPException(status_code=400, detail="нужны список утверждений и список верных")
    elif kind == "single_choice":
        if not isinstance(answer.get("correct", ""), str):
            raise HTTPException(status_code=400, detail="верный вариант — строка")
    elif kind == "free_text":
        if not isinstance(answer.get("reference", ""), str):
            raise HTTPException(status_code=400, detail="эталон — строка")
    elif kind == "quiz_board":
        for key in ("category", "question", "answer_text"):
            if not payload.get(key):
                raise HTTPException(status_code=400, detail=f"в вопросе нет поля {key}")
        if not isinstance(payload.get("value", 0), int):
            raise HTTPException(status_code=400, detail="номинал — целое число")
    elif kind == "video_question":
        if not payload.get("video"):
            raise HTTPException(status_code=400, detail="нет пути к видео")
        if not isinstance(answer.get("reference", ""), str):
            raise HTTPException(status_code=400, detail="эталон — строка")


@router.get("/master/contests/{contest_id}/tasks")
async def tasks_page(contest_id: str, request: Request, conn: Conn):
    contest = _contest(conn, contest_id)
    return templates.TemplateResponse(
        request,
        "master/tasks.html",
        {"request": request, "contest": contest, "tasks": list_tasks(conn, contest.id)},
    )


@router.post("/master/contests/{contest_id}/tasks")
async def tasks_create(contest_id: str, request: Request, conn: Conn):
    contest = _contest(conn, contest_id)
    form = await request.form()
    payload = _json_object(form, "payload")
    answer = _json_object(form, "answer")
    _validate_task(contest.kind, payload, answer)
    numbers = [task.no for task in list_tasks(conn, contest.id)]
    create_task(conn, contest.id, max(numbers or [0]) + 1, payload, answer)
    return RedirectResponse(f"/master/contests/{contest.id}/tasks", status_code=303)


@router.post("/master/tasks/{task_id}")
async def tasks_update(task_id: str, request: Request, conn: Conn):
    task = get_task(conn, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="задание не найдено")
    contest = _contest(conn, task.contest_id)
    form = await request.form()
    payload = _json_object(form, "payload") if "payload" in form else task.payload
    answer = _json_object(form, "answer") if "answer" in form else task.answer
    _validate_task(contest.kind, payload, answer)
    update_task(conn, task_id, payload=payload, answer=answer)
    return RedirectResponse(f"/master/contests/{contest.id}/tasks", status_code=303)


@router.post("/master/tasks/{task_id}/delete")
async def tasks_delete(task_id: str, conn: Conn):
    task = get_task(conn, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="задание не найдено")
    contest = get_contest(conn, task.contest_id)
    if contest is not None and find_run(conn, contest.event_id) is not None:
        raise HTTPException(status_code=409, detail="партия уже начата")
    delete_task(conn, task_id)
    return RedirectResponse(f"/master/contests/{task.contest_id}/tasks", status_code=303)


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
