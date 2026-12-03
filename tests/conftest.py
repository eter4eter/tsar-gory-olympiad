from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.db import connect, init_db
from app.main import create_app
from app.store.content import create_contest, create_task
from app.store.events import create_event
from app.store.teams import create_team


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        db_path=tmp_path / "olympiad.sqlite3",
        media_dir=tmp_path / "media",
        pin="2468",
        port=8000,
    )


@pytest.fixture
def conn(settings: Settings):
    init_db(settings.db_path)
    connection = connect(settings.db_path)
    yield connection
    connection.close()


@pytest.fixture
def event(conn):
    return create_event(conn, "Олимпиада 2026", "2026-12-20")


@pytest.fixture
def teams(conn, event):
    return [create_team(conn, event.id, f"Команда {index}") for index in range(1, 4)]


@pytest.fixture
def contest_c1(conn, event):
    contest = create_contest(
        conn, event.id, 1, 1, "multi_choice3", "Исправленному верить", 120, 420
    )
    for number in range(1, 4):
        create_task(conn, contest.id, number, payload={"statements": []}, answer={"correct": []})
    return contest


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
