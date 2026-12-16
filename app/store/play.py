from __future__ import annotations

import json
import random
import secrets
import sqlite3
import time

from app.domain.audio import audio_state
from app.domain.media import audio_sources
from app.domain.models import Contest
from app.domain.run import Run, fresh_state
from app.domain.timer import deadline, is_over
from app.store.content import list_tasks


def _row_to_run(row: sqlite3.Row) -> Run:
    return Run(
        id=row["id"],
        event_id=row["event_id"],
        state=json.loads(row["state"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def start_run(conn: sqlite3.Connection, event_id: str) -> Run:
    now = time.time()
    run_id = secrets.token_hex(6)
    state = fresh_state()
    conn.execute(
        "INSERT INTO runs(id, event_id, state, created_at, updated_at) VALUES(?, ?, ?, ?, ?)",
        (run_id, event_id, json.dumps(state, ensure_ascii=False), now, now),
    )
    conn.commit()
    return Run(id=run_id, event_id=event_id, state=state, created_at=now, updated_at=now)


def load_run(conn: sqlite3.Connection, run_id: str) -> Run:
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise KeyError(run_id)
    return _row_to_run(row)


def save_run(conn: sqlite3.Connection, run: Run) -> None:
    now = time.time()
    run.updated_at = now
    conn.execute(
        "UPDATE runs SET state = ?, updated_at = ? WHERE id = ?",
        (json.dumps(run.state, ensure_ascii=False), now, run.id),
    )
    conn.commit()


def find_run(conn: sqlite3.Connection, event_id: str) -> Run | None:
    row = conn.execute(
        "SELECT * FROM runs WHERE event_id = ? ORDER BY created_at DESC LIMIT 1", (event_id,)
    ).fetchone()
    return _row_to_run(row) if row else None


def open_contest(
    conn: sqlite3.Connection,
    run: Run,
    contest: Contest,
    team_ids: list[str],
    now: float,
) -> Run:
    tasks = list_tasks(conn, contest.id)
    if not tasks:
        raise ValueError("в конкурсе нет заданий")
    pool = tasks[:]
    random.shuffle(pool)
    conn.execute(
        "DELETE FROM attempts WHERE run_id = ? AND contest_id = ?", (run.id, contest.id)
    )
    for index, team_id in enumerate(team_ids):
        task_id = pool[0].id if contest.kind == "video_question" else pool[index % len(pool)].id
        conn.execute(
            "INSERT OR REPLACE INTO assignments(run_id, contest_id, team_id, task_id)"
            " VALUES(?, ?, ?, ?)",
            (run.id, contest.id, team_id, task_id),
        )
    audio_srcs = audio_sources((contest.payload or {}).get("audio"))
    audio = audio_state(audio_srcs, "intro", now, contest.id)
    work_deadline = (
        None
        if audio or contest.kind == "video_question"
        else (deadline(now, contest.work_seconds) if contest.work_seconds else None)
    )
    run.state.update(
        {
            "contest_id": contest.id,
            "phase": "audio" if audio else "work",
            "audio": audio,
            "sound": None,
            "pending_quiz": None,
            "quiz_wrong_pending": False,
            "work_deadline": work_deadline,
            "paused_remaining": None,
            "extensions": {},
            "slides_started_at": None if audio else now,
            "quiz": None,
            "video": None,
            "voice": None,
        }
    )
    run.state.pop("quiz_converted", None)
    run.state.pop("quiz_raw", None)
    save_run(conn, run)
    return run


def close_contest(conn: sqlite3.Connection, run: Run, now: float) -> Run:
    contest_id = run.state.get("contest_id")
    if contest_id:
        conn.execute(
            "UPDATE attempts SET submitted = 1 WHERE run_id = ? AND contest_id = ?",
            (run.id, contest_id),
        )
        conn.commit()
    run.state["phase"] = "collect"
    run.state["paused_remaining"] = None
    run.state["audio"] = None
    run.state["sound"] = None
    run.state["pending_quiz"] = None
    run.state["quiz_wrong_pending"] = False
    save_run(conn, run)
    return run


def pause(conn: sqlite3.Connection, run: Run, now: float) -> Run:
    work_deadline = run.state.get("work_deadline")
    if work_deadline is not None:
        run.state["paused_remaining"] = max(0, work_deadline - now)
        run.state["work_deadline"] = None
        save_run(conn, run)
    return run


def resume(conn: sqlite3.Connection, run: Run, now: float) -> Run:
    remaining = run.state.get("paused_remaining")
    if remaining is not None:
        run.state["work_deadline"] = now + remaining
        run.state["paused_remaining"] = None
        save_run(conn, run)
    return run


def extend(
    conn: sqlite3.Connection,
    run: Run,
    seconds: int,
    team_id: str | None = None,
    now: float | None = None,
) -> Run:
    if team_id:
        extensions = run.state.get("extensions") or {}
        extensions[team_id] = extensions.get(team_id, 0) + seconds
        run.state["extensions"] = extensions
    elif run.state.get("paused_remaining") is not None:
        run.state["paused_remaining"] += seconds
    elif run.state.get("work_deadline") is not None:
        run.state["work_deadline"] += seconds
    save_run(conn, run)
    return run


def team_deadline(run: Run, team_id: str) -> float | None:
    base = run.state.get("work_deadline")
    if base is None:
        return None
    return base + (run.state.get("extensions") or {}).get(team_id, 0)


def _attempt_row(conn: sqlite3.Connection, run_id: str, contest_id: str, team_id: str):
    return conn.execute(
        "SELECT t.answer, t.submitted, t.updated_at FROM attempts t"
        " WHERE t.run_id = ? AND t.contest_id = ? AND t.team_id = ?",
        (run_id, contest_id, team_id),
    ).fetchone()


def save_draft(
    conn: sqlite3.Connection,
    run: Run,
    contest_id: str,
    team_id: str,
    task_id: str,
    answer: dict,
    now: float,
) -> None:
    existing = _attempt_row(conn, run.id, contest_id, team_id)
    if existing is not None and existing["submitted"]:
        return
    conn.execute(
        "INSERT INTO attempts(run_id, contest_id, team_id, task_id, answer, submitted, updated_at)"
        " VALUES(?, ?, ?, ?, ?, 0, ?)"
        " ON CONFLICT(run_id, contest_id, team_id) DO UPDATE SET"
        " task_id = excluded.task_id, answer = excluded.answer, updated_at = excluded.updated_at",
        (run.id, contest_id, team_id, task_id, json.dumps(answer, ensure_ascii=False), now),
    )
    conn.commit()


def submit(
    conn: sqlite3.Connection,
    run: Run,
    contest_id: str,
    team_id: str,
    task_id: str,
    answer: dict,
    now: float,
) -> bool:
    if run.state.get("phase") != "work":
        return False
    if is_over(team_deadline(run, team_id), now):
        return False
    conn.execute(
        "INSERT INTO attempts(run_id, contest_id, team_id, task_id, answer, submitted, updated_at)"
        " VALUES(?, ?, ?, ?, ?, 1, ?)"
        " ON CONFLICT(run_id, contest_id, team_id) DO UPDATE SET"
        " task_id = excluded.task_id, answer = excluded.answer, submitted = 1,"
        " updated_at = excluded.updated_at",
        (run.id, contest_id, team_id, task_id, json.dumps(answer, ensure_ascii=False), now),
    )
    conn.commit()
    return True


def attempt_for(
    conn: sqlite3.Connection,
    run_id: str,
    contest_id: str,
    team_id: str,
) -> dict | None:
    row = conn.execute(
        "SELECT a.task_id, t.answer, t.submitted, t.updated_at"
        " FROM assignments a LEFT JOIN attempts t"
        " ON t.run_id = a.run_id AND t.contest_id = a.contest_id AND t.team_id = a.team_id"
        " WHERE a.run_id = ? AND a.contest_id = ? AND a.team_id = ?",
        (run_id, contest_id, team_id),
    ).fetchone()
    if row is None:
        return None
    return {
        "task_id": row["task_id"],
        "answer": json.loads(row["answer"]) if row["answer"] else None,
        "submitted": bool(row["submitted"]),
        "updated_at": row["updated_at"],
    }


def list_attempts(conn: sqlite3.Connection, run_id: str, contest_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT a.team_id, a.task_id, t.answer, t.submitted, t.updated_at"
        " FROM assignments a LEFT JOIN attempts t"
        " ON t.run_id = a.run_id AND t.contest_id = a.contest_id AND t.team_id = a.team_id"
        " WHERE a.run_id = ? AND a.contest_id = ? ORDER BY a.team_id",
        (run_id, contest_id),
    ).fetchall()
    return [
        {
            "team_id": row["team_id"],
            "task_id": row["task_id"],
            "answer": json.loads(row["answer"]) if row["answer"] else None,
            "submitted": bool(row["submitted"]),
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


def is_frozen(conn: sqlite3.Connection, run_id: str, contest_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM frozen WHERE run_id = ? AND contest_id = ?", (run_id, contest_id)
    ).fetchone()
    return row is not None


def freeze(conn: sqlite3.Connection, run_id: str, contest_id: str, now: float) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO frozen(run_id, contest_id, frozen_at) VALUES(?, ?, ?)",
        (run_id, contest_id, now),
    )
    conn.commit()


def unfreeze(conn: sqlite3.Connection, run_id: str, contest_id: str) -> None:
    conn.execute(
        "DELETE FROM frozen WHERE run_id = ? AND contest_id = ?", (run_id, contest_id)
    )
    conn.commit()


def set_computed(
    conn: sqlite3.Connection,
    run_id: str,
    contest_id: str,
    team_id: str,
    value: int,
    now: float,
) -> None:
    conn.execute(
        "INSERT INTO scores(run_id, contest_id, team_id, computed, override, reason, updated_at)"
        " VALUES(?, ?, ?, ?, NULL, NULL, ?)"
        " ON CONFLICT(run_id, contest_id, team_id) DO UPDATE SET"
        " computed = excluded.computed, updated_at = excluded.updated_at",
        (run_id, contest_id, team_id, value, now),
    )
    conn.commit()


def set_override(
    conn: sqlite3.Connection,
    run_id: str,
    contest_id: str,
    team_id: str,
    value: int,
    reason: str,
    now: float,
) -> None:
    conn.execute(
        "INSERT INTO scores(run_id, contest_id, team_id, computed, override, reason, updated_at)"
        " VALUES(?, ?, ?, 0, ?, ?, ?)"
        " ON CONFLICT(run_id, contest_id, team_id) DO UPDATE SET"
        " override = excluded.override, reason = excluded.reason, updated_at = excluded.updated_at",
        (run_id, contest_id, team_id, value, reason, now),
    )
    conn.commit()


def score_for(
    conn: sqlite3.Connection, run_id: str, contest_id: str, team_id: str
) -> dict | None:
    row = conn.execute(
        "SELECT computed, override, reason FROM scores"
        " WHERE run_id = ? AND contest_id = ? AND team_id = ?",
        (run_id, contest_id, team_id),
    ).fetchone()
    if row is None:
        return None
    return {"computed": row["computed"], "override": row["override"], "reason": row["reason"]}


def audit(
    conn: sqlite3.Connection,
    run_id: str,
    actor: str,
    kind: str,
    payload: dict,
    now: float | None = None,
) -> None:
    conn.execute(
        "INSERT INTO audit(run_id, at, actor, kind, payload) VALUES(?, ?, ?, ?, ?)",
        (
            run_id,
            time.time() if now is None else now,
            actor,
            kind,
            json.dumps(payload, ensure_ascii=False),
        ),
    )
    conn.commit()


def _audit_row(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "run_id": row["run_id"],
        "at": row["at"],
        "actor": row["actor"],
        "kind": row["kind"],
        "payload": json.loads(row["payload"]),
    }


def last_audit(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 1").fetchone()
    return _audit_row(row) if row else None


def list_audit(conn: sqlite3.Connection, limit: int = 200) -> list[dict]:
    rows = conn.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_audit_row(row) for row in rows]


def reset_run(conn: sqlite3.Connection, run: Run, now: float | None = None) -> None:
    audit(conn, run.id, "master", "run_reset", {}, now=now)
    conn.execute("DELETE FROM runs WHERE id = ?", (run.id,))
    conn.commit()
