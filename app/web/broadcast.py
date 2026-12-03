import sqlite3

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
