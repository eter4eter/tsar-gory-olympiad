import secrets
import sqlite3

from app.domain.models import Event


def _row_to_event(row: sqlite3.Row) -> Event:
    return Event(id=row["id"], name=row["name"], date=row["date"])


def create_event(conn: sqlite3.Connection, name: str, date: str) -> Event:
    event_id = secrets.token_hex(4)
    conn.execute("INSERT INTO events(id, name, date) VALUES(?, ?, ?)", (event_id, name, date))
    conn.commit()
    return Event(id=event_id, name=name, date=date)


def list_events(conn: sqlite3.Connection) -> list[Event]:
    rows = conn.execute("SELECT * FROM events ORDER BY date, name").fetchall()
    return [_row_to_event(r) for r in rows]


def get_event(conn: sqlite3.Connection, event_id: str) -> Event | None:
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    return _row_to_event(row) if row else None
