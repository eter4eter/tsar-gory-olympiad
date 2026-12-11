from __future__ import annotations

import json
import secrets
import sqlite3

from app.domain.models import Contest, Task

_CONTEST_FIELDS = {
    "round_no",
    "order_no",
    "kind",
    "title",
    "work_seconds",
    "contest_seconds",
    "rubric",
    "payload",
}
_TASK_FIELDS = {"no", "payload", "answer"}


def _row_to_contest(row: sqlite3.Row) -> Contest:
    return Contest(
        id=row["id"],
        event_id=row["event_id"],
        round_no=row["round_no"],
        order_no=row["order_no"],
        kind=row["kind"],
        title=row["title"],
        work_seconds=row["work_seconds"],
        contest_seconds=row["contest_seconds"],
        rubric=json.loads(row["rubric"]),
        payload=json.loads(row["payload"]),
    )


def _row_to_task(row: sqlite3.Row) -> Task:
    return Task(
        id=row["id"],
        contest_id=row["contest_id"],
        no=row["no"],
        payload=json.loads(row["payload"]),
        answer=json.loads(row["answer"]),
    )


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def create_contest(
    conn: sqlite3.Connection,
    event_id: str,
    round_no: int,
    order_no: int,
    kind: str,
    title: str,
    work_seconds: int | None = None,
    contest_seconds: int | None = None,
    rubric: dict | None = None,
    payload: dict | None = None,
) -> Contest:
    contest_id = secrets.token_hex(4)
    conn.execute(
        "INSERT INTO contests(id, event_id, round_no, order_no, kind, title,"
        " work_seconds, contest_seconds, rubric, payload) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            contest_id,
            event_id,
            round_no,
            order_no,
            kind,
            title,
            work_seconds,
            contest_seconds,
            _dumps(rubric or {}),
            _dumps(payload or {}),
        ),
    )
    conn.commit()
    return get_contest(conn, contest_id)


def get_contest(conn: sqlite3.Connection, contest_id: str) -> Contest | None:
    row = conn.execute("SELECT * FROM contests WHERE id = ?", (contest_id,)).fetchone()
    return _row_to_contest(row) if row else None


def list_contests(conn: sqlite3.Connection, event_id: str) -> list[Contest]:
    rows = conn.execute(
        "SELECT * FROM contests WHERE event_id = ? ORDER BY round_no, order_no", (event_id,)
    ).fetchall()
    return [_row_to_contest(r) for r in rows]


def update_contest(conn: sqlite3.Connection, contest_id: str, **fields) -> Contest:
    unknown = set(fields) - _CONTEST_FIELDS
    if unknown:
        raise ValueError(f"unknown fields: {sorted(unknown)}")
    if fields:
        values = {name: (_dumps(v) if name in {"rubric", "payload"} else v) for name, v in fields.items()}
        assignments = ", ".join(f"{name} = ?" for name in values)
        conn.execute(
            f"UPDATE contests SET {assignments} WHERE id = ?", (*values.values(), contest_id)
        )
        conn.commit()
    contest = get_contest(conn, contest_id)
    if contest is None:
        raise KeyError(contest_id)
    return contest


def delete_contest(conn: sqlite3.Connection, contest_id: str) -> None:
    conn.execute("DELETE FROM contests WHERE id = ?", (contest_id,))
    conn.commit()


def create_task(
    conn: sqlite3.Connection,
    contest_id: str,
    no: int,
    payload: dict,
    answer: dict,
) -> Task:
    task_id = secrets.token_hex(4)
    conn.execute(
        "INSERT INTO tasks(id, contest_id, no, payload, answer) VALUES(?, ?, ?, ?, ?)",
        (task_id, contest_id, no, _dumps(payload), _dumps(answer)),
    )
    conn.commit()
    return get_task(conn, task_id)


def get_task(conn: sqlite3.Connection, task_id: str) -> Task | None:
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_task(row) if row else None


def list_tasks(conn: sqlite3.Connection, contest_id: str) -> list[Task]:
    rows = conn.execute(
        "SELECT * FROM tasks WHERE contest_id = ? ORDER BY no", (contest_id,)
    ).fetchall()
    return [_row_to_task(r) for r in rows]


def update_task(conn: sqlite3.Connection, task_id: str, **fields) -> Task:
    unknown = set(fields) - _TASK_FIELDS
    if unknown:
        raise ValueError(f"unknown fields: {sorted(unknown)}")
    if fields:
        values = {name: (_dumps(v) if name in {"payload", "answer"} else v) for name, v in fields.items()}
        assignments = ", ".join(f"{name} = ?" for name in values)
        conn.execute(f"UPDATE tasks SET {assignments} WHERE id = ?", (*values.values(), task_id))
        conn.commit()
    task = get_task(conn, task_id)
    if task is None:
        raise KeyError(task_id)
    return task


def delete_task(conn: sqlite3.Connection, task_id: str) -> None:
    conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
