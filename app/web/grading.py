import time

from app.domain.scoring import DEFAULT_MATRIX, score_multi_choice3, score_single_choice
from app.store.content import get_task
from app.store.play import list_attempts, set_computed


def _matrix(contest) -> dict[tuple[int, int], int]:
    raw = (contest.rubric or {}).get("matrix") or {}
    if not raw:
        return DEFAULT_MATRIX
    return {tuple(int(part) for part in key.split(",")): int(value) for key, value in raw.items()}


def compute_scores(conn, run, contest) -> dict[str, int]:
    results: dict[str, int] = {}
    for attempt in list_attempts(conn, run.id, contest.id):
        task = get_task(conn, attempt["task_id"])
        answer = attempt["answer"] or {}
        if contest.kind == "multi_choice3":
            correct = (task.answer.get("correct") if task else []) or []
            value = score_multi_choice3(answer.get("selected") or [], correct, _matrix(contest))
        elif contest.kind == "single_choice":
            correct = (task.answer.get("correct") if task else "") or ""
            value = score_single_choice(answer.get("selected"), correct)
        else:
            continue
        set_computed(conn, run.id, contest.id, attempt["team_id"], value, time.time())
        results[attempt["team_id"]] = value
    return results
