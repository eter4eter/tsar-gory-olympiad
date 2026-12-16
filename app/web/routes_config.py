import time
from datetime import date
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse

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
from app.store.events import create_event, list_events, update_event
from app.store.play import find_run, list_audit
from app.store.settings import AUDIO_KEYS, get_audio_settings, save_audio_settings
from app.store.teams import list_teams
from app.web.config_forms import (
    build_task,
    contest_view,
    parse_audio_lines,
    parse_payload,
    parse_rubric,
    task_items,
)
from app.web.deps import Conn
from app.web.media import save_upload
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
    event = _events(conn)
    if event is None:
        raise HTTPException(status_code=404, detail="нет событий")
    return event


def _contest(conn, contest_id: str):
    contest = get_contest(conn, contest_id)
    if contest is None:
        raise HTTPException(status_code=404, detail="конкурс не найден")
    return contest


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
        {
            "request": request,
            "event": event,
            "views": [contest_view(c) for c in contests],
            "teams": list_teams(conn, event.id),
        },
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
    for name in ("work_seconds", "round_no", "order_no"):
        if name in form:
            fields[name] = _int_field(form, name)
    try:
        fields["rubric"] = parse_rubric(contest.kind, form, contest.rubric)
        fields["payload"] = parse_payload(form, contest.payload)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    update_contest(conn, contest_id, **fields)
    return RedirectResponse("/master/contests", status_code=303)


@router.get("/master/settings")
async def settings_page(request: Request, conn: Conn):
    current = get_audio_settings(conn)
    texts = {key: "\n".join(srcs) for key, srcs in current.items()}
    return templates.TemplateResponse(
        request, "master/settings.html", {"request": request, "settings": texts}
    )


@router.post("/master/settings")
async def settings_save(request: Request, conn: Conn):
    form = await request.form()
    values = {}
    try:
        for key in AUDIO_KEYS:
            if key in form:
                values[key] = parse_audio_lines(form.get(key))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    save_audio_settings(conn, values)
    return RedirectResponse("/master/settings", status_code=303)


@router.get("/master/audit")
async def audit_page(request: Request, conn: Conn):
    rows = [
        {
            **row,
            "at_text": time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(row["at"])),
        }
        for row in list_audit(conn)
    ]
    return templates.TemplateResponse(
        request, "master/audit.html", {"request": request, "rows": rows}
    )


@router.post("/master/media")
async def media_upload(request: Request, file: Annotated[UploadFile, File()]):
    return save_upload(file, request.app.state.settings.media_dir)


@router.get("/master/media")
async def media_page(request: Request):
    media_dir = request.app.state.settings.media_dir
    paths = (
        sorted(
            (path for path in media_dir.iterdir() if path.is_file()),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        if media_dir.exists()
        else []
    )
    files = [
        {
            "name": path.name,
            "size": path.stat().st_size,
            "size_kb": max(1, round(path.stat().st_size / 1024)),
            "url": f"/media/{path.name}",
        }
        for path in paths
    ]
    return templates.TemplateResponse(
        request, "master/media.html", {"request": request, "files": files}
    )


@router.post("/master/media/upload")
async def media_upload_form(request: Request, file: Annotated[UploadFile, File()]):
    save_upload(file, request.app.state.settings.media_dir)
    return RedirectResponse("/master/media", status_code=303)


@router.post("/master/contests/{contest_id}/delete")
async def contests_delete(contest_id: str, conn: Conn):
    contest = get_contest(conn, contest_id)
    if contest is None:
        raise HTTPException(status_code=404, detail="конкурс не найден")
    if find_run(conn, contest.event_id) is not None:
        raise HTTPException(status_code=409, detail="партия уже начата")
    delete_contest(conn, contest_id)
    return RedirectResponse("/master/contests", status_code=303)


def _validate_task(kind: str, payload: dict, answer: dict) -> None:
    if "description" in payload and not isinstance(payload["description"], str):
        raise HTTPException(status_code=400, detail="описание задания — строка")
    if kind == "multi_choice3":
        if not isinstance(payload.get("statements", []), list) or not isinstance(
            answer.get("correct", []), list
        ):
            raise HTTPException(status_code=400, detail="нужны список утверждений и список верных")
        if "explanation" in answer and not isinstance(answer["explanation"], str):
            raise HTTPException(status_code=400, detail="пояснение — строка")
    elif kind == "single_choice":
        if not isinstance(answer.get("correct", ""), str):
            raise HTTPException(status_code=400, detail="верный вариант — строка")
        if "explanation" in answer and not isinstance(answer["explanation"], str):
            raise HTTPException(status_code=400, detail="пояснение — строка")
    elif kind == "free_text":
        if not isinstance(answer.get("reference", ""), str):
            raise HTTPException(status_code=400, detail="эталон — строка")
        if "explanation" in answer and not isinstance(answer["explanation"], str):
            raise HTTPException(status_code=400, detail="пояснение — строка")
        hints = payload.get("hints")
        if hints is not None and (
            not isinstance(hints, list)
            or len(hints) > 3
            or not all(isinstance(hint, str) for hint in hints)
        ):
            raise HTTPException(status_code=400, detail="подсказки — до трёх строк")
    elif kind == "quiz_board":
        for key in ("category", "question", "answer_text"):
            if not payload.get(key):
                raise HTTPException(status_code=400, detail=f"в вопросе нет поля {key}")
        if not isinstance(payload.get("value", 0), int):
            raise HTTPException(status_code=400, detail="номинал — целое число")
        media = payload.get("media", [])
        if not isinstance(media, list) or not all(isinstance(item, str) for item in media):
            raise HTTPException(status_code=400, detail="вложения — список путей")
    elif kind == "video_question":
        if not payload.get("video"):
            raise HTTPException(status_code=400, detail="нет пути к видео")
        if not isinstance(answer.get("reference", ""), str):
            raise HTTPException(status_code=400, detail="эталон — строка")


def _task_number(form, conn, contest) -> int:
    raw = str(form.get("no") or "").strip()
    if not raw:
        return max((task.no for task in list_tasks(conn, contest.id)), default=0) + 1
    return _int_field(form, "no")


@router.get("/master/contests/{contest_id}/tasks")
async def tasks_page(contest_id: str, request: Request, conn: Conn):
    contest = _contest(conn, contest_id)
    tasks = list_tasks(conn, contest.id)
    return templates.TemplateResponse(
        request,
        "master/tasks.html",
        {
            "request": request,
            "contest": contest,
            "views": [
                {
                    "task": task,
                    "items": task_items(task.payload),
                    "statements": task.payload.get("statements") or [],
                }
                for task in tasks
            ],
        },
    )


@router.post("/master/contests/{contest_id}/tasks")
async def tasks_create(contest_id: str, request: Request, conn: Conn):
    contest = _contest(conn, contest_id)
    if contest.kind == "video_question" and list_tasks(conn, contest.id):
        raise HTTPException(status_code=409, detail="у видео-конкурса одно задание")
    form = await request.form()
    try:
        payload, answer = build_task(contest.kind, form)
        _validate_task(contest.kind, payload, answer)
        number = _task_number(form, conn, contest)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    create_task(conn, contest.id, number, payload, answer)
    return RedirectResponse(f"/master/contests/{contest.id}/tasks", status_code=303)


@router.post("/master/tasks/{task_id}")
async def tasks_update(task_id: str, request: Request, conn: Conn):
    task = get_task(conn, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="задание не найдено")
    contest = _contest(conn, task.contest_id)
    form = await request.form()
    if not str(form.get("no") or "").strip():
        raise HTTPException(status_code=400, detail="номер задания обязателен")
    try:
        payload, answer = build_task(contest.kind, form, task.payload, task.answer)
        _validate_task(contest.kind, payload, answer)
        number = _int_field(form, "no")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    update_task(conn, task_id, no=number, payload=payload, answer=answer)
    target = str(form.get("next") or "")
    if not target.startswith("/master/"):
        target = f"/master/contests/{contest.id}/tasks"
    return RedirectResponse(target, status_code=303)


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
