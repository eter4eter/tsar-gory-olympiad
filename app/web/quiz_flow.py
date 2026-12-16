from __future__ import annotations

import sqlite3
import time
from dataclasses import asdict

from app.domain.quiz import QuizState, start_quiz
from app.domain.rank import DEFAULT_PLACE_POINTS, quiz_points
from app.domain.run import Run
from app.domain.standings import standings
from app.store.content import list_tasks
from app.store.play import score_for, set_computed
from app.store.teams import list_teams
from app.web.views import totals


def start_quiz_for(conn: sqlite3.Connection, run: Run, contest, now: float) -> None:
    tasks = list_tasks(conn, contest.id)
    questions = {task.id: "open" for task in tasks}
    team_ids = [team.id for team in list_teams(conn, run.event_id)]
    order = standings(team_ids, totals(conn, run))
    first = order[-1].team_id if order else team_ids[0]
    run.state["quiz"] = asdict(start_quiz(questions, first, now=now))


def load_quiz(run: Run) -> QuizState | None:
    raw = run.state.get("quiz")
    if not raw:
        return None
    state = dict(raw)
    state.pop("fallback_chooser", None)
    return QuizState(**state)


def store_quiz(run: Run, quiz: QuizState) -> None:
    run.state["quiz"] = asdict(quiz)


def store_pending_quiz(run: Run, quiz: QuizState) -> None:
    run.state["pending_quiz"] = asdict(quiz)


def add_points(
    conn: sqlite3.Connection, run: Run, contest, team_id: str, delta: int, now: float
) -> None:
    current = score_for(conn, run.id, contest.id, team_id)
    base = current["computed"] if current else 0
    set_computed(conn, run.id, contest.id, team_id, base + delta, now)


def apply_outcome(conn: sqlite3.Connection, run: Run, contest, outcome: dict, now: float) -> None:
    if outcome["award"]:
        team_id, value = outcome["award"]
        add_points(conn, run, contest, team_id, value, now)
    if outcome["penalty"]:
        team_id, value = outcome["penalty"]
        add_points(conn, run, contest, team_id, -value, now)


def convert_quiz_scores(
    conn: sqlite3.Connection,
    run: Run,
    contest,
    now: float | None = None,
) -> dict[str, int]:
    moment = time.time() if now is None else now
    raw = {
        team.id: (score_for(conn, run.id, contest.id, team.id) or {"computed": 0})["computed"]
        for team in list_teams(conn, run.event_id)
    }
    table = (contest.rubric or {}).get("places") or DEFAULT_PLACE_POINTS
    converted = quiz_points(raw, table)
    run.state["quiz_raw"] = raw
    for team_id, points in converted.items():
        set_computed(conn, run.id, contest.id, team_id, points, moment)
    run.state["quiz_converted"] = True
    return converted
