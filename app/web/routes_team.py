import time
from typing import Annotated

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse

from app.domain.audio import audio_state, quiz_button_audio
from app.domain.media import media_items
from app.domain.quiz import buzz, quiz_image, select_question, tick
from app.domain.timer import remaining
from app.store.content import get_contest, get_task, list_tasks
from app.store.play import (
    attempt_for,
    find_run,
    save_draft,
    save_run,
    submit,
    team_deadline,
)
from app.store.teams import list_teams, team_by_code, team_by_machine_ip
from app.web.broadcast import broadcast, broadcast_master
from app.web.config_forms import task_items
from app.web.contest_flow import all_submitted, close_and_score
from app.web.deps import Conn
from app.web.grading import score_attempt
from app.web.quiz_flow import load_quiz, store_pending_quiz, store_quiz
from app.web.templating import templates

router = APIRouter()

ANSWER_KINDS = ("multi_choice3", "single_choice", "free_text")  # , "video_question")


def _team(conn, code: str):
    team = team_by_code(conn, code)
    if team is None:
        raise HTTPException(status_code=404, detail="команда не найдена")
    return team


def _context(request: Request, team) -> dict:
    return {
        "request": request,
        "team": team,
    }


def _page(request: Request, conn, team):
    context = _context(request, team)
    run = find_run(conn, team.event_id)
    context |= {
        "version": str(run.updated_at) if run is not None else "",
        "contest_audio": run.state.get("audio") if run is not None else None,
        "sound_audio": run.state.get("sound") if run is not None else None,
        "server_now": time.time(),
    }
    if run is None or run.state.get("phase") in (None, "idle"):
        return templates.TemplateResponse(
            request, "team/wait.html", context | {"message": "Ждём начала олимпиады"}
        )
    if run.state.get("paused_remaining") is not None:
        return templates.TemplateResponse(
            request, "team/pause.html", context | {"loader_text": "Пауза"}
        )
    if run.state.get("phase") == "audio":
        contest = get_contest(conn, run.state["contest_id"])
        return templates.TemplateResponse(
            request,
            "team/audio.html",
            context | {"contest": contest, "contest_audio": run.state.get("audio") or {}},
        )
    if run.state.get("phase") == "outro":
        return templates.TemplateResponse(request, "team/done.html", context)
    if run.state.get("phase") not in ("work",):
        closed = get_contest(conn, run.state["contest_id"]) if run.state.get("contest_id") else None
        if closed is not None and closed.kind in ANSWER_KINDS:
            attempt = attempt_for(conn, run.id, closed.id, team.id)
            task = get_task(conn, attempt["task_id"]) if attempt else None
            return templates.TemplateResponse(
                request,
                "team/answers.html",
                context
                | {
                    "contest": closed,
                    "task": task,
                    "items": task_items(task.payload) if task else [],
                    "selected": (attempt["answer"] or {}).get("selected") if attempt else None,
                },
            )
        return templates.TemplateResponse(
            request, "team/done.html", context | {"message": "Ответ сохранён"}
        )
    contest = get_contest(conn, run.state["contest_id"])
    attempt = attempt_for(conn, run.id, contest.id, team.id)
    task = get_task(conn, attempt["task_id"]) if attempt else None
    answer = (attempt["answer"] or {}) if attempt else {}
    deadline = team_deadline(run, team.id)
    context |= {
        "contest": contest,
        "task": task,
        "selected": answer.get("selected") or [],
        "text": answer.get("text") or "",
        "submitted": attempt["submitted"] if attempt else False,
        "deadline": deadline,
        "server_now": time.time(),
        "remaining": remaining(deadline, time.time()),
    }
    if contest.kind == "multi_choice3":
        return templates.TemplateResponse(request, "team/task_multi.html", context)
    if contest.kind == "quiz_board":
        quiz = load_quiz(run)
        questions = [
            {
                "id": item.id,
                "category": item.payload.get("category") or "",
                "value": item.payload.get("value") or 0,
                "status": (quiz.questions if quiz else {}).get(item.id, "open"),
                "image": quiz_image(item.id),
            }
            for item in list_tasks(conn, contest.id)
        ]
        groups = {}
        for question in questions:
            groups.setdefault(question["category"], []).append(question)
        current = get_task(conn, quiz.current) if quiz and quiz.current else None
        names = {item.id: item.name for item in list_teams(conn, contest.event_id)}
        quiz_status = ""
        if quiz:
            if quiz.phase == "select":
                quiz_status = "Выбирает: " + names.get(quiz.chooser, "")
            elif quiz.phase == "think":
                quiz_status = "Отвечает: " + names.get(quiz.chooser, "")
            elif quiz.phase == "steal":
                quiz_status = "Перехват"
            elif quiz.phase == "answering":
                quiz_status = "Отвечает: " + names.get(quiz.buzz, "")
            elif quiz.phase == "finished":
                quiz_status = "Вопросы закончились"
        context |= {
            "quiz": quiz,
            "questions": questions,
            "quiz_groups": list(groups.items()),
            "quiz_rows": len(groups),
            "is_chooser": bool(quiz and quiz.chooser == team.id),
            "quiz_task": current,
            "quiz_media": media_items((current.payload or {}).get("media")) if current else [],
            "quiz_status": quiz_status,
        }
        return templates.TemplateResponse(request, "team/quiz.html", context)
    if contest.kind == "video_question":
        video = run.state.get("video") or {}
        context |= {
            "video": video,
            "answers_open": video.get("answers_deadline") is not None,
        }
        return templates.TemplateResponse(request, "team/video_answer.html", context)
    if contest.kind == "free_text":
        context |= {
            "hints": (task.payload.get("hints") or []) if task else [],
            "taken": answer.get("hints") or [],
        }
        return templates.TemplateResponse(request, "team/task_text.html", context)
    if contest.kind == "single_choice":
        context |= {"items": task_items(task.payload) if task else []}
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
    return RedirectResponse(f"/team/{team.id}", status_code=303)


@router.get("/team/{code}/events")
async def team_events(request: Request, code: str, conn: Conn):
    team = _team(conn, code)
    run = find_run(conn, team.event_id)
    hub = request.app.state.hub
    initial = {"version": str(run.updated_at) if run is not None else ""}
    return StreamingResponse(hub.stream(f"team:{team.id}", initial), media_type="text/event-stream")


def _open_contest(conn, team):
    run = find_run(conn, team.event_id)
    if run is None or run.state.get("phase") != "work":
        raise HTTPException(status_code=409, detail="приём ответов закрыт")
    if run.state.get("paused_remaining") is not None:
        raise HTTPException(status_code=409, detail="конкурс на паузе")
    contest = get_contest(conn, run.state["contest_id"])
    attempt = attempt_for(conn, run.id, contest.id, team.id)
    if attempt is None:
        raise HTTPException(status_code=409, detail="задание ещё не выдано")
    return run, contest, attempt


@router.post("/team/{code}/answer")
async def team_answer(
    code: str,
    request: Request,
    payload: Annotated[dict, Body()],
    conn: Conn,
):
    team = _team(conn, code)
    run, contest, attempt = _open_contest(conn, team)
    now = time.time()
    if contest.kind == "video_question":
        video = run.state.get("video") or {}
        if video.get("answers_deadline") is None:
            raise HTTPException(status_code=409, detail="окно ответов ещё не открыто")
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
        answer = dict(attempt["answer"] or {})
        answer["text"] = str(payload.get("text") or "")
    elif contest.kind == "video_question":
        answer = {"text": str(payload.get("text") or "")}
    else:
        raise HTTPException(status_code=400, detail="конкурс не принимает ответы")
    save_draft(conn, run, contest.id, team.id, attempt["task_id"], answer, now)
    score_attempt(conn, run, contest, team.id, attempt["task_id"], answer, now)
    broadcast_master(request.app, conn, run)
    return {"ok": True}


@router.post("/team/{code}/hint")
async def team_hint(
    code: str,
    request: Request,
    payload: Annotated[dict, Body()],
    conn: Conn,
):
    team = _team(conn, code)
    run, contest, attempt = _open_contest(conn, team)
    if contest.kind != "free_text":
        raise HTTPException(status_code=400, detail="конкурс не поддерживает подсказки")
    if attempt["submitted"]:
        raise HTTPException(status_code=409, detail="ответ уже отправлен")
    deadline = team_deadline(run, team.id)
    now = time.time()
    if deadline is not None and now > deadline:
        raise HTTPException(status_code=409, detail="время вышло")
    task = get_task(conn, attempt["task_id"])
    hints = (task.payload.get("hints") or []) if task else []
    index = payload.get("index")
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(hints):
        raise HTTPException(status_code=400, detail="неверный номер подсказки")
    answer = dict(attempt["answer"] or {})
    taken = answer.get("hints") or []
    if index in taken:
        return {"ok": True}
    answer["hints"] = taken + [index]
    save_draft(conn, run, contest.id, team.id, attempt["task_id"], answer, now)
    broadcast_master(request.app, conn, run)
    return {"ok": True}


@router.post("/team/{code}/finish")
async def team_finish(code: str, request: Request, conn: Conn):
    team = _team(conn, code)
    run, contest, attempt = _open_contest(conn, team)
    now = time.time()
    answer = attempt["answer"] or {}
    if contest.kind == "video_question":
        video = run.state.get("video") or {}
        if video.get("answers_deadline") is None:
            raise HTTPException(status_code=409, detail="окно ответов ещё не открыто")
    if contest.kind == "multi_choice3" and not answer.get("selected"):
        raise HTTPException(status_code=400, detail="ничего не выбрано")
    if not submit(conn, run, contest.id, team.id, attempt["task_id"], answer, now):
        raise HTTPException(status_code=409, detail="время вышло")
    score_attempt(conn, run, contest, team.id, attempt["task_id"], answer, now)
    if all_submitted(conn, run, contest.id):
        run = close_and_score(conn, run, contest, now=now, actor="system", auto=True)
        broadcast(request.app, conn, run)
    else:
        broadcast_master(request.app, conn, run)
    return {"ok": True}


def _quiz(conn, team):
    run, contest, _ = _open_contest(conn, team)
    if contest.kind != "quiz_board":
        raise HTTPException(status_code=400, detail="идёт не «Свояк»")
    quiz = load_quiz(run)
    if quiz is None:
        raise HTTPException(status_code=409, detail="«Свояк» не начат")
    return run, contest, quiz


def _quiz_audio_active(run) -> bool:
    audio = run.state.get("audio")
    return bool(audio and audio.get("stage") == "quiz")


@router.post("/team/{code}/quiz/select")
async def quiz_select(
    code: str,
    request: Request,
    payload: Annotated[dict, Body()],
    conn: Conn,
):
    team = _team(conn, code)
    run, _, quiz = _quiz(conn, team)
    if _quiz_audio_active(run):
        raise HTTPException(status_code=409, detail="звучит аудио")
    now = time.time()
    quiz = tick(quiz, now)
    task = get_task(conn, str(payload.get("task_id") or ""))
    if task is None:
        raise HTTPException(status_code=404, detail="вопрос не найден")
    if quiz.phase != "select" or quiz.chooser != team.id:
        raise HTTPException(status_code=409, detail="сейчас выбирает другая команда")
    quiz = select_question(quiz, task.id, team.id, int(task.payload.get("value") or 0), now)
    run.state["quiz_wrong_pending"] = False
    run.state["pending_quiz"] = None
    store_quiz(run, quiz)
    save_run(conn, run)
    broadcast(request.app, conn, run)
    return {"ok": True}


@router.post("/team/{code}/buzz")
async def quiz_buzz(code: str, request: Request, conn: Conn):
    team = _team(conn, code)
    run, contest, quiz = _quiz(conn, team)
    if _quiz_audio_active(run):
        raise HTTPException(status_code=409, detail="звучит аудио")
    now = time.time()
    quiz = tick(quiz, now)
    if quiz.phase != "steal":
        raise HTTPException(status_code=409, detail="перехват сейчас недоступен")
    quiz = buzz(quiz, team.id, now)
    if quiz.buzz != team.id:
        raise HTTPException(status_code=409, detail="перехват уже занят")
    if run.state.get("quiz_wrong_pending"):
        run.state["quiz_wrong_pending"] = False
        srcs = quiz_button_audio(contest.payload or {}, "wrong", team.id)
        audio = audio_state(srcs, "quiz", now, contest.id)
        if audio:
            run.state["audio"] = audio
            store_pending_quiz(run, quiz)
            save_run(conn, run)
            broadcast(request.app, conn, run)
            return {"ok": True}
    store_quiz(run, quiz)
    save_run(conn, run)
    broadcast(request.app, conn, run)
    return {"ok": True}
