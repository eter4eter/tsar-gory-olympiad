import sqlite3

from app.domain.run import Run
from app.store.content import get_task, list_tasks

ANSWER_SECONDS = 180


def start_video_for(conn: sqlite3.Connection, run: Run, contest, now: float) -> None:
    tasks = list_tasks(conn, contest.id)
    run.state["video"] = {
        "task_id": tasks[0].id if tasks else None,
        "answers_deadline": None,
        "revealed": False,
        "started_at": now,
    }


def load_video(run: Run) -> dict:
    return run.state.setdefault(
        "video",
        {"task_id": None, "answers_deadline": None, "revealed": False, "started_at": None},
    )


def current_task(conn: sqlite3.Connection, video: dict):
    task_id = video.get("task_id")
    return get_task(conn, task_id) if task_id else None


def open_answers(run: Run, now: float) -> None:
    video = load_video(run)
    deadline = now + ANSWER_SECONDS
    video["answers_deadline"] = deadline
    run.state["work_deadline"] = deadline


def reveal(run: Run) -> None:
    load_video(run)["revealed"] = True
