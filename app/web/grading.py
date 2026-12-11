from __future__ import annotations

import time

from app.domain.scoring import DEFAULT_MATRIX, score_multi_choice3, score_single_choice
from app.store.content import get_task
from app.store.play import list_attempts, set_computed


def _matrix(contest) -> dict[tuple[int, int], int]:
    raw = (contest.rubric or {}).get("matrix") or {}
    if not raw:
        return DEFAULT_MATRIX
    return {tuple(int(part) for part in key.split(",")): int(value) for key, value in raw.items()}


def _value(contest, task, answer: dict) -> int | None:
    if contest.kind == "multi_choice3":
        correct = (task.answer.get("correct") if task else []) or []
        return score_multi_choice3(answer.get("selected") or [], correct, _matrix(contest))
    if contest.kind == "single_choice":
        correct = (task.answer.get("correct") if task else "") or ""
        return score_single_choice(answer.get("selected"), correct)
    return None


def score_attempt(conn, run, contest, team_id, task_id, answer, now=None) -> int | None:
    value = _value(contest, get_task(conn, task_id), answer)
    if value is None:
        return None
    set_computed(conn, run.id, contest.id, team_id, value, time.time() if now is None else now)
    return value


def compute_scores(conn, run, contest) -> dict[str, int]:
    results: dict[str, int] = {}
    for attempt in list_attempts(conn, run.id, contest.id):
        value = _value(contest, get_task(conn, attempt["task_id"]), attempt["answer"] or {})
        if value is None:
            continue
        set_computed(conn, run.id, contest.id, attempt["team_id"], value, time.time())
        results[attempt["team_id"]] = value
    return results
