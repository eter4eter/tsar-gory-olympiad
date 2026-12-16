from __future__ import annotations

import hashlib
import json
import sqlite3
import time

from app.domain.media import media_items
from app.domain.quiz import quiz_image
from app.domain.run import Run
from app.domain.scoring import hint_count
from app.domain.standings import standings
from app.domain.timer import remaining
from app.store.content import get_contest, get_task, list_tasks
from app.store.play import attempt_for, team_deadline
from app.store.teams import list_teams

TEAM_ROCKETS = (
    "/static/img/rockets/ship_team1_blue.svg",
    "/static/img/rockets/ship_team2_cyan.svg",
    "/static/img/rockets/ship_team3_magenta.svg",
    "/static/img/rockets/ship_team4_violet.svg",
    "/static/img/rockets/ship_team5_teal.svg",
    "/static/img/rockets/ship_team6_yellow.svg",
    "/static/img/rockets/ship_team7_orange.svg",
    "/static/img/rockets/ship_team8_pink.svg",
)


def totals(conn: sqlite3.Connection, run: Run) -> dict[str, int]:
    sums = {team.id: 0 for team in list_teams(conn, run.event_id)}
    rows = conn.execute(
        "SELECT team_id, computed, override FROM scores WHERE run_id = ?", (run.id,)
    ).fetchall()
    for row in rows:
        value = row["override"] if row["override"] is not None else row["computed"]
        sums[row["team_id"]] = sums.get(row["team_id"], 0) + value
    answers = conn.execute(
        "SELECT team_id, answer FROM attempts WHERE run_id = ?", (run.id,)
    ).fetchall()
    for row in answers:
        answer = json.loads(row["answer"]) if row["answer"] else None
        sums[row["team_id"]] = sums.get(row["team_id"], 0) - hint_count(answer)
    return sums


def review_version(conn: sqlite3.Connection, run: Run, contest_id: str) -> str:
    rows = conn.execute(
        "SELECT a.team_id, a.submitted, a.answer, s.computed, s.override, s.reason"
        " FROM attempts a LEFT JOIN scores s ON s.run_id = a.run_id"
        " AND s.contest_id = a.contest_id AND s.team_id = a.team_id"
        " WHERE a.run_id = ? AND a.contest_id = ? ORDER BY a.team_id",
        (run.id, contest_id),
    ).fetchall()
    extra = [run.state.get("quiz"), run.state.get("video")]
    return hashlib.sha1(repr([tuple(row) for row in rows] + extra).encode()).hexdigest()


def _slides(contest, state: dict, now: float) -> tuple[dict | None, int, int]:
    payload = (contest.payload or {}) if contest else {}
    slides_payload = payload.get("slides") or {}
    images = slides_payload.get("images") or []
    if not images:
        return None, 0, 0
    seconds = slides_payload.get("seconds") or 8
    started = state.get("slides_started_at")
    index = 0
    if started is not None:
        index = int((now - started) // seconds)
        if slides_payload.get("loop"):
            index %= len(images)
        index = min(index, len(images) - 1)
    return {"images": images, "seconds": seconds}, index, len(images)


def _video_board(conn, run: Run, contest, role: str) -> dict | None:
    video = run.state.get("video") or {}
    task_id = video.get("task_id")
    task = get_task(conn, task_id) if task_id else None
    if task is None:
        return None
    revealed = bool(video.get("revealed"))
    return {
        "src": (task.payload or {}).get("video"),
        "question": (task.payload or {}).get("question"),
        "answers_deadline": video.get("answers_deadline"),
        "revealed": revealed,
        "reference": (
            (task.answer or {}).get("reference") if revealed and role != "team" else None
        ),
    }


def _quiz_board(conn, contest, state: dict, role: str) -> dict:
    quiz = state.get("quiz") or {}
    board = {"quiz": quiz, "current": None, "tasks": []}
    if contest is None:
        return board
    tasks = list_tasks(conn, contest.id)
    board["tasks"] = [
        {
            "id": task.id,
            "category": task.payload.get("category") or "",
            "value": task.payload.get("value") or 0,
            "status": quiz.get("questions", {}).get(task.id, "open"),
            "image": quiz_image(task.id),
        }
        for task in tasks
    ]
    current_id = quiz.get("current") if state.get("phase") == "work" else None
    if current_id:
        task = get_task(conn, current_id)
        if task is not None:
            board["current"] = {
                "id": task.id,
                "category": task.payload.get("category") or "",
                "value": task.payload.get("value") or 0,
                "text": task.payload.get("question") or "",
                "media": media_items(task.payload.get("media")),
                "answer": (task.payload.get("answer_text") if role == "master" else None),
            }
    return board


def _contest_description(conn, contest, state: dict) -> str:
    if contest is None:
        return ""
    tasks = list_tasks(conn, contest.id)
    if contest.kind == "quiz_board":
        current_id = (state.get("quiz") or {}).get("current") if state.get("phase") == "work" else None
        tasks = [task for task in tasks if task.id == current_id]
    for task in tasks:
        description = (task.payload or {}).get("description")
        if description:
            return description
    return ""


def _board(conn, run: Run, contest, role: str) -> dict:
    board = {"quiz": None, "video": None, "current": None, "tasks": []}
    if contest is None:
        return board
    if contest.kind == "quiz_board":
        board |= _quiz_board(conn, contest, run.state, role)
    if contest.kind == "video_question":
        board["video"] = _video_board(conn, run, contest, role)
    return board


def snapshot(
    conn: sqlite3.Connection,
    run: Run,
    role: str,
    team_id: str | None = None,
    now: float | None = None,
) -> dict:
    moment = time.time() if now is None else now
    state = run.state
    contest = get_contest(conn, state["contest_id"]) if state.get("contest_id") else None
    team_totals = totals(conn, run)
    slides, slides_index, slides_count = _slides(contest, state, moment)

    payload = {
        "server_now": moment,
        "version": str(run.updated_at),
        "phase": state.get("phase"),
        "audio": state.get("audio"),
        "sound": state.get("sound"),
        "paused": state.get("paused_remaining") is not None,
        "contest": (
            {
                "id": contest.id,
                "kind": contest.kind,
                "title": contest.title,
                "description": _contest_description(conn, contest, state),
                "audio": state.get("audio") if state.get("phase") == "audio" else None,
                "round_no": contest.round_no,
                "work_seconds": contest.work_seconds,
            }
            if contest
            else None
        ),
        "teams": [
            {
                "id": team.id,
                "name": team.name,
                "color": team.color,
                "total": team_totals.get(team.id, 0),
                "rocket": TEAM_ROCKETS[index % len(TEAM_ROCKETS)],
            }
            for index, team in enumerate(list_teams(conn, run.event_id))
        ],
        "work_remaining": remaining(state.get("work_deadline"), moment),
        "slides": slides,
        "slides_index": slides_index,
        "slides_count": slides_count,
        "slides_started_at": state.get("slides_started_at"),
        "voice": state.get("voice"),
        "board": _board(conn, run, contest, role),
    }
    if role == "master":
        payload["review"] = (
            {
                "contest_id": state["contest_id"],
                "version": review_version(conn, run, state["contest_id"]),
            }
            if state.get("contest_id")
            else None
        )
    if payload["phase"] in ("results", "round_results", "final"):
        names = {team["id"]: team["name"] for team in payload["teams"]}
        rockets = {team["id"]: team["rocket"] for team in payload["teams"]}
        ordered = standings([team["id"] for team in payload["teams"]], team_totals)
        payload["board"]["standings"] = [
            {
                "team_id": standing.team_id,
                "name": names.get(standing.team_id),
                "place": standing.place,
                "total": standing.total,
                "rocket": rockets.get(standing.team_id),
            }
            for standing in ordered
        ]
        if payload["phase"] == "final":
            payload["board"]["winner"] = ordered[0].team_id if ordered else None

    if role == "team" and team_id:
        payload["teams"] = []
        deadline = team_deadline(run, team_id)
        attempt = (
            attempt_for(conn, run.id, state["contest_id"], team_id)
            if state.get("contest_id")
            else None
        )
        task = get_task(conn, attempt["task_id"]) if attempt else None
        task_payload = dict(task.payload) if task else None
        if contest is not None and contest.kind == "quiz_board" and task_payload is not None:
            task_payload.pop("answer_text", None)
        if task_payload is not None:
            task_payload.pop("hints", None)
        payload["work_remaining"] = remaining(deadline, moment) if deadline is not None else 0
        payload["my"] = {
            "team_id": team_id,
            "answer": attempt["answer"] if attempt else None,
            "deadline": deadline,
            "task": ({"id": task.id, "no": task.no, "payload": task_payload} if task else None),
            "submitted": attempt["submitted"] if attempt else False,
        }
    return payload
