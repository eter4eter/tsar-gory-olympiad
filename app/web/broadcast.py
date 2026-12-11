import sqlite3
import time

from fastapi import FastAPI

from app.domain.run import Run
from app.store.teams import list_teams
from app.web.views import snapshot


def broadcast(app: FastAPI, conn: sqlite3.Connection, run: Run) -> None:
    hub = app.state.hub
    hub.publish("screen", snapshot(conn, run, "screen"))
    hub.publish("master", snapshot(conn, run, "master"))
    for team in list_teams(conn, run.event_id):
        hub.publish(f"team:{team.id}", snapshot(conn, run, "team", team.id))


def broadcast_master(app: FastAPI, conn: sqlite3.Connection, run: Run) -> None:
    app.state.hub.publish("master", snapshot(conn, run, "master"))


def broadcast_idle(app: FastAPI) -> None:
    hub = app.state.hub
    now = time.time()
    hub.publish(
        "screen",
        {"phase": "idle", "server_now": now, "teams": [], "contest": None, "slides": None},
    )
    hub.publish("master", {"phase": "idle", "server_now": now, "work_remaining": 0})
