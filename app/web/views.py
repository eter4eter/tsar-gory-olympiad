import sqlite3
import time

from app.domain.run import Run
from app.domain.standings import standings
from app.domain.timer import remaining
from app.store.content import get_contest, get_task, list_tasks
from app.store.play import attempt_for, team_deadline
from app.store.teams import list_teams


def totals(conn: sqlite3.Connection, run: Run) -> dict[str, int]:
    sums = {team.id: 0 for team in list_teams(conn, run.event_id)}
    rows = conn.execute(
        "SELECT team_id, computed, override FROM scores WHERE run_id = ?", (run.id,)
    ).fetchall()
    for row in rows:
        value = row["override"] if row["override"] is not None else row["computed"]
        sums[row["team_id"]] = sums.get(row["team_id"], 0) + value
    return sums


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


def _video_board(conn, run: Run, contest, role: str) -> dict:
    video = run.state.get("video") or {}
    order = video.get("order") or []
    index = video.get("index", -1)
    team_id = order[index] if 0 <= index < len(order) else None
    names = {team.id: team.name for team in list_teams(conn, run.event_id)}
    task = None
    if team_id is not None:
        attempt = attempt_for(conn, run.id, contest.id, team_id)
        task = get_task(conn, attempt["task_id"]) if attempt else None
    board = {
        "team_id": team_id,
        "team_name": names.get(team_id),
        "src": (task.payload or {}).get("video") if task else None,
        "question": (task.payload or {}).get("question") if task else None,
        "index": index,
        "count": len(order),
        "answers_deadline": video.get("answers_deadline"),
        "revealed": bool(video.get("revealed")),
        "answers": [],
    }
    if board["revealed"] and role != "team":
        board["answers"] = video.get("answers") or []
    return board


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
        }
        for task in tasks
    ]
    current_id = quiz.get("current")
    if current_id:
        task = get_task(conn, current_id)
        if task is not None:
            board["current"] = {
                "id": task.id,
                "category": task.payload.get("category") or "",
                "value": task.payload.get("value") or 0,
                "text": task.payload.get("question") or "",
                "answer": (
                    task.payload.get("answer_text") if role == "master" else None
                ),
            }
    return board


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
        "phase": state.get("phase"),
        "contest": (
            {
                "id": contest.id,
                "kind": contest.kind,
                "title": contest.title,
                "round_no": contest.round_no,
                "work_seconds": contest.work_seconds,
                "contest_seconds": contest.contest_seconds,
            }
            if contest
            else None
        ),
        "teams": [
            {"id": team.id, "name": team.name, "color": team.color, "total": team_totals.get(team.id, 0)}
            for team in list_teams(conn, run.event_id)
        ],
        "work_remaining": remaining(state.get("work_deadline"), moment),
        "contest_remaining": remaining(state.get("contest_deadline"), moment),
        "slides": slides,
        "slides_index": slides_index,
        "slides_count": slides_count,
        "slides_started_at": state.get("slides_started_at"),
        "voice": state.get("voice"),
        "board": _board(conn, run, contest, role),
    }
    if payload["phase"] == "final":
        names = {team["id"]: team["name"] for team in payload["teams"]}
        ordered = standings([team["id"] for team in payload["teams"]], team_totals)
        payload["board"]["standings"] = [
            {
                "team_id": standing.team_id,
                "name": names.get(standing.team_id),
                "place": standing.place,
                "total": standing.total,
            }
            for standing in ordered
        ]
        payload["board"]["winner"] = ordered[0].team_id if ordered else None

    if role == "team" and team_id:
        deadline = team_deadline(run, team_id)
        attempt = attempt_for(conn, run.id, state["contest_id"], team_id) if state.get("contest_id") else None
        task = get_task(conn, attempt["task_id"]) if attempt else None
        task_payload = dict(task.payload) if task else None
        if contest is not None and contest.kind == "quiz_board" and task_payload is not None:
            task_payload.pop("answer_text", None)
        payload["work_remaining"] = remaining(deadline, moment) if deadline is not None else 0
        payload["my"] = {
            "team_id": team_id,
            "answer": attempt["answer"] if attempt else None,
            "deadline": deadline,
            "task": (
                {"id": task.id, "no": task.no, "payload": task_payload} if task else None
            ),
            "submitted": attempt["submitted"] if attempt else False,
        }
    return payload
