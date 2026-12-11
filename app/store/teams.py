from __future__ import annotations

import secrets
import sqlite3

from app.domain.models import Team

_FIELDS = {"name", "faculty", "color", "position", "machine_ip"}


def _row_to_team(row: sqlite3.Row) -> Team:
    return Team(
        id=row["id"],
        event_id=row["event_id"],
        name=row["name"],
        faculty=row["faculty"],
        color=row["color"],
        position=row["position"],
        machine_ip=row["machine_ip"],
    )


def create_team(
    conn: sqlite3.Connection,
    event_id: str,
    name: str,
    faculty: str = "",
    color: str = "#888888",
    machine_ip: str | None = None,
) -> Team:
    team_id = secrets.token_hex(4)
    position = conn.execute(
        "SELECT COUNT(*) AS n FROM teams WHERE event_id = ?", (event_id,)
    ).fetchone()["n"]
    conn.execute(
        "INSERT INTO teams(id, event_id, name, faculty, color, position, machine_ip)"
        " VALUES(?, ?, ?, ?, ?, ?, ?)",
        (team_id, event_id, name, faculty, color, position, machine_ip),
    )
    conn.commit()
    return get_team(conn, team_id)


def get_team(conn: sqlite3.Connection, team_id: str) -> Team | None:
    row = conn.execute("SELECT * FROM teams WHERE id = ?", (team_id,)).fetchone()
    return _row_to_team(row) if row else None


def list_teams(conn: sqlite3.Connection, event_id: str) -> list[Team]:
    rows = conn.execute(
        "SELECT * FROM teams WHERE event_id = ? ORDER BY position, rowid", (event_id,)
    ).fetchall()
    return [_row_to_team(r) for r in rows]


def _renumber(conn: sqlite3.Connection, ordered_ids: list[str]) -> None:
    for index, team_id in enumerate(ordered_ids):
        conn.execute("UPDATE teams SET position = ? WHERE id = ?", (index, team_id))


def update_team(conn: sqlite3.Connection, team_id: str, **fields) -> Team:
    unknown = set(fields) - _FIELDS
    if unknown:
        raise ValueError(f"unknown fields: {sorted(unknown)}")
    current = get_team(conn, team_id)
    if current is None:
        raise KeyError(team_id)
    if "position" in fields:
        rest = [t.id for t in list_teams(conn, current.event_id) if t.id != team_id]
        index = max(0, min(int(fields.pop("position")), len(rest)))
        rest.insert(index, team_id)
        _renumber(conn, rest)
    if fields:
        assignments = ", ".join(f"{name} = ?" for name in fields)
        conn.execute(
            f"UPDATE teams SET {assignments} WHERE id = ?", (*fields.values(), team_id)
        )
    conn.commit()
    return get_team(conn, team_id)


def delete_team(conn: sqlite3.Connection, team_id: str) -> None:
    team = get_team(conn, team_id)
    conn.execute("DELETE FROM teams WHERE id = ?", (team_id,))
    if team is not None:
        rest = [t.id for t in list_teams(conn, team.event_id)]
        _renumber(conn, rest)
    conn.commit()


def reorder_teams(conn: sqlite3.Connection, event_id: str, ordered_ids: list[str]) -> None:
    known = [team.id for team in list_teams(conn, event_id)]
    order = [team_id for team_id in ordered_ids if team_id in known]
    order += [team_id for team_id in known if team_id not in order]
    _renumber(conn, order)
    conn.commit()


def team_by_code(conn: sqlite3.Connection, code: str) -> Team | None:
    return get_team(conn, code)


def team_by_ip(conn: sqlite3.Connection, event_id: str, ip: str) -> Team | None:
    row = conn.execute(
        "SELECT * FROM teams WHERE event_id = ? AND machine_ip = ?", (event_id, ip)
    ).fetchone()
    return _row_to_team(row) if row else None


def team_by_machine_ip(conn: sqlite3.Connection, ip: str) -> Team | None:
    row = conn.execute(
        "SELECT * FROM teams WHERE machine_ip = ? ORDER BY rowid LIMIT 1", (ip,)
    ).fetchone()
    return _row_to_team(row) if row else None
