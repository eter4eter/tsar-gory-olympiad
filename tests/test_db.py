import sqlite3

import pytest

from app.db import connect, init_db


def test_init_twice_and_foreign_keys(tmp_path):
    path = tmp_path / "db.sqlite3"
    init_db(path)
    init_db(path)
    conn = connect(path)
    tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"teams", "contests", "tasks", "runs", "attempts", "scores", "audit"} <= tables
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO teams(id,event_id,name) VALUES('t1','missing','X')")
