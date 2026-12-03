import sqlite3
import time

from app.domain.run import Run
from app.store.content import get_task
from app.store.play import attempt_for
from app.store.teams import list_teams
from app.web.views import totals

ANSWER_SECONDS = 180


def start_video_for(conn: sqlite3.Connection, run: Run, contest, now: float) -> None:
    team_totals = totals(conn, run)
    order = sorted(
        (team.id for team in list_teams(conn, run.event_id)),
        key=lambda team_id: team_totals.get(team_id, 0),
        reverse=True,
    )
    run.state["video"] = {
        "order": order,
        "index": -1,
        "answers_deadline": None,
        "revealed": False,
        "started_at": now,
    }


def load_video(run: Run) -> dict:
    return run.state.setdefault(
        "video",
        {"order": [], "index": -1, "answers_deadline": None, "revealed": False},
    )


def current_team(video: dict) -> str | None:
    order = video.get("order") or []
    index = video.get("index", -1)
    return order[index] if 0 <= index < len(order) else None


def current_task(conn: sqlite3.Connection, run: Run, contest, video: dict):
    team_id = current_team(video)
    if team_id is None:
        return None
    attempt = attempt_for(conn, run.id, contest.id, team_id)
    return get_task(conn, attempt["task_id"]) if attempt else None


def open_answers(run: Run, now: float) -> None:
    video = load_video(run)
    deadline = now + ANSWER_SECONDS
    video["answers_deadline"] = deadline
    run.state["work_deadline"] = deadline
    run.state["contest_deadline"] = deadline


def reveal(conn: sqlite3.Connection, run: Run, contest) -> list[dict]:
    video = load_video(run)
    video["revealed"] = True
    names = {team.id: team.name for team in list_teams(conn, run.event_id)}
    rows = []
    for team_id in video.get("order") or []:
        attempt = attempt_for(conn, run.id, contest.id, team_id)
        task = get_task(conn, attempt["task_id"]) if attempt else None
        rows.append(
            {
                "team_id": team_id,
                "team_name": names.get(team_id, team_id),
                "question": (task.payload or {}).get("question") if task else None,
                "reference": (task.answer or {}).get("reference") if task else None,
            }
        )
    video["answers"] = rows
    return rows


def now() -> float:
    return time.time()
