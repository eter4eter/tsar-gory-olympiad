import csv
import io
import json
import sqlite3
from collections.abc import Iterable

from app.domain.run import Run
from app.domain.scoring import hint_count


def results_rows(conn: sqlite3.Connection, run: Run) -> list[dict]:
    teams = conn.execute(
        "SELECT id, name FROM teams WHERE event_id = ? ORDER BY position, rowid",
        (run.event_id,),
    ).fetchall()
    contests = conn.execute(
        "SELECT id, title FROM contests WHERE event_id = ? ORDER BY round_no, order_no",
        (run.event_id,),
    ).fetchall()
    scores = {
        (row["contest_id"], row["team_id"]): (
            row["override"] if row["override"] is not None else row["computed"]
        )
        for row in conn.execute(
            "SELECT contest_id, team_id, computed, override FROM scores WHERE run_id = ?",
            (run.id,),
        )
    }
    penalties = {
        (row["contest_id"], row["team_id"]): hint_count(
            json.loads(row["answer"]) if row["answer"] else None
        )
        for row in conn.execute(
            "SELECT contest_id, team_id, answer FROM attempts WHERE run_id = ?", (run.id,)
        )
    }
    return [
        {
            "team": team["name"],
            "contest": contest["title"],
            "points": scores.get((contest["id"], team["id"]), 0)
            - penalties.get((contest["id"], team["id"]), 0),
        }
        for team in teams
        for contest in contests
    ]


def results_csv(rows: Iterable[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["team", "contest", "points"])
    for row in rows:
        writer.writerow([row["team"], row["contest"], row["points"]])
    return buffer.getvalue()
