from __future__ import annotations

import time

from app.store.play import audit, close_contest, is_frozen, list_attempts, save_run
from app.web.grading import compute_scores
from app.web.quiz_flow import convert_quiz_scores


def all_submitted(conn, run, contest_id: str) -> bool:
    attempts = list_attempts(conn, run.id, contest_id)
    return bool(attempts) and all(attempt["submitted"] for attempt in attempts)


def close_and_score(conn, run, contest, now: float | None = None, actor: str = "master", auto: bool = False):
    moment = time.time() if now is None else now
    run = close_contest(conn, run, moment)
    if not is_frozen(conn, run.id, contest.id):
        if contest.kind in ("multi_choice3", "single_choice"):
            compute_scores(conn, run, contest)
        if contest.kind == "quiz_board" and not run.state.get("quiz_converted"):
            convert_quiz_scores(conn, run, contest, moment)
            save_run(conn, run)
    audit(
        conn,
        run.id,
        actor,
        "contest_close",
        {"contest_id": contest.id, "auto": auto},
        now=moment,
    )
    return run
