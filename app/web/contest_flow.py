from __future__ import annotations

import time

from app.domain.audio import audio_state
from app.domain.media import audio_sources
from app.domain.timer import deadline
from app.store.play import audit, close_contest, is_frozen, list_attempts, save_run
from app.web.grading import compute_scores
from app.web.quiz_flow import convert_quiz_scores, start_quiz_for
from app.web.video_flow import start_video_for


def all_submitted(conn, run, contest_id: str) -> bool:
    attempts = list_attempts(conn, run.id, contest_id)
    return bool(attempts) and all(attempt["submitted"] for attempt in attempts)


def start_contest_runtime(conn, run, contest, now: float):
    if run.state.get("phase") != "work":
        return run
    if contest.kind == "quiz_board":
        start_quiz_for(conn, run, contest, now)
    if contest.kind == "video_question":
        start_video_for(conn, run, contest, now)
    save_run(conn, run)
    return run


def finish_audio_stage(conn, run, contest, now: float):
    audio = run.state.get("audio")
    if not audio:
        return run
    stage = audio.get("stage") or "intro"
    run.state["audio"] = None
    if stage == "intro":
        if contest is None or run.state.get("phase") != "audio":
            save_run(conn, run)
            return run
        run.state["phase"] = "work"
        run.state["work_deadline"] = (
            deadline(now, contest.work_seconds)
            if contest.kind != "video_question" and contest.work_seconds
            else None
        )
        run.state["slides_started_at"] = now
        return start_contest_runtime(conn, run, contest, now)
    if stage == "outro":
        run.state["phase"] = "collect"
    elif stage == "quiz":
        pending = run.state.get("pending_quiz")
        if pending is not None:
            run.state["quiz"] = pending
            run.state["pending_quiz"] = None
    save_run(conn, run)
    return run


def close_and_score(conn, run, contest, now: float | None = None, actor: str = "master", auto: bool = False):
    moment = time.time() if now is None else now
    run = close_contest(conn, run, moment)
    if not is_frozen(conn, run.id, contest.id):
        if contest.kind in ("multi_choice3", "single_choice"):
            compute_scores(conn, run, contest)
        if contest.kind == "quiz_board" and not run.state.get("quiz_converted"):
            convert_quiz_scores(conn, run, contest, moment)
            save_run(conn, run)
    outro = audio_state(
        audio_sources((contest.payload or {}).get("outro_audio")),
        "outro",
        moment,
        contest.id,
    )
    if outro:
        run.state["phase"] = "outro"
        run.state["audio"] = outro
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
