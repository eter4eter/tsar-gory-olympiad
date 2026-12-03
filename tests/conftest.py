import time
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.db import connect, init_db
from app.main import create_app
from app.store.content import create_contest, create_task, list_tasks, update_contest, update_task
from app.store.events import create_event
from app.store.play import (
    attempt_for,
    open_contest,
    save_draft,
    save_run,
    set_computed,
    start_run,
)
from app.store.teams import create_team
from app.web.video_flow import start_video_for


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
def run(conn, event):
    return start_run(conn, event.id)


@pytest.fixture
def two_attempts(conn, run, teams, contest_c1):
    open_contest(conn, run, contest_c1, [t.id for t in teams], now=1000.0)
    for team in teams[:2]:
        assignment = attempt_for(conn, run.id, contest_c1.id, team.id)
        save_draft(
            conn,
            run,
            contest_c1.id,
            team.id,
            assignment["task_id"],
            {"selected": ["a"]},
            now=1010.0,
        )
    return run


@pytest.fixture
def seeded_c1(conn, event, teams, contest_c1):
    run = start_run(conn, event.id)
    open_contest(conn, run, contest_c1, [t.id for t in teams], now=time.time())
    return {"run": run, "contest": contest_c1, "teams": teams, "event": event}


@pytest.fixture
def contest_c2(conn, event):
    contest = create_contest(conn, event.id, 1, 2, "free_text", "Где логика?", 120, 420)
    create_task(
        conn,
        contest.id,
        1,
        payload={"images": [], "prompt": "Что это?"},
        answer={"reference": "кетоацидоз"},
    )
    return contest


@pytest.fixture
def seeded_c2(conn, event, teams, contest_c2):
    run = start_run(conn, event.id)
    open_contest(conn, run, contest_c2, [t.id for t in teams], now=time.time())
    return {"run": run, "contest": contest_c2, "teams": teams, "event": event}


@pytest.fixture
def seeded_c2_expired(conn, event, teams, contest_c2):
    run = start_run(conn, event.id)
    past = time.time() - 600
    open_contest(conn, run, contest_c2, [t.id for t in teams], now=past)
    team = teams[0]
    assignment = attempt_for(conn, run.id, contest_c2.id, team.id)
    save_draft(
        conn,
        run,
        contest_c2.id,
        team.id,
        assignment["task_id"],
        {"text": "кетоацидоз"},
        now=past + 10,
    )
    return {"run": run, "contest": contest_c2, "teams": teams, "event": event}


@pytest.fixture
def contest_c3(conn, event):
    contest = create_contest(conn, event.id, 1, 3, "single_choice", "Пятый лишний", 60, 300)
    create_task(
        conn,
        contest.id,
        1,
        payload={"items": [{"id": "i1", "text": "A"}, {"id": "i3", "text": "C"}]},
        answer={"correct": "i3"},
    )
    return contest


@pytest.fixture
def seeded_c3(conn, event, teams, contest_c3):
    run = start_run(conn, event.id)
    open_contest(conn, run, contest_c3, [t.id for t in teams], now=time.time())
    return {"run": run, "contest": contest_c3, "teams": teams, "event": event}


@pytest.fixture
def seeded_event(event, teams, contest_c1, contest_c2, contest_c3):
    return {
        "event": event,
        "teams": teams,
        "c1": contest_c1,
        "c2": contest_c2,
        "c3": contest_c3,
    }


@pytest.fixture
def seeded_open(conn, seeded_event):
    run = start_run(conn, seeded_event["event"].id)
    open_contest(
        conn,
        run,
        seeded_event["c1"],
        [team.id for team in seeded_event["teams"]],
        now=1000.0,
    )
    return seeded_event | {"run": run}


@pytest.fixture
def seeded_c1_answered(conn, seeded_c1):
    team = seeded_c1["teams"][0]
    attempt = attempt_for(conn, seeded_c1["run"].id, seeded_c1["contest"].id, team.id)
    update_task(conn, attempt["task_id"], answer={"correct": ["a", "b", "c"]})
    save_draft(
        conn,
        seeded_c1["run"],
        seeded_c1["contest"].id,
        team.id,
        attempt["task_id"],
        {"selected": ["a", "b", "c"]},
        now=time.time(),
    )
    return seeded_c1 | {"team": team, "task_id": attempt["task_id"]}


@pytest.fixture
def run_with_slides(conn, event, teams):
    images = [f"/media/slide-{index}.png" for index in range(1, 6)]
    contest = create_contest(
        conn,
        event.id,
        1,
        1,
        "multi_choice3",
        "Слайды",
        120,
        420,
        payload={"slides": {"images": images, "seconds": 8}},
    )
    create_task(conn, contest.id, 1, payload={}, answer={})
    run = start_run(conn, event.id)
    open_contest(conn, run, contest, [team.id for team in teams], now=1000.0)
    return run


@pytest.fixture
def seeded_c1_with_voice(conn, event, teams, contest_c1):
    update_contest(
        conn,
        contest_c1.id,
        payload={
            "voice": [
                {"id": "rules", "text": "Правила конкурса", "src": "/media/rules.mp3"},
                {"id": "start", "text": "Начали", "src": "/media/start.mp3"},
            ]
        },
    )
    run = start_run(conn, event.id)
    open_contest(conn, run, contest_c1, [team.id for team in teams], now=time.time())
    return {"run": run, "contest": contest_c1, "teams": teams, "event": event}


@pytest.fixture
def contest_quiz(conn, event):
    contest = create_contest(conn, event.id, 2, 1, "quiz_board", "Свояк", None, 2400)
    create_task(
        conn,
        contest.id,
        1,
        payload={"category": "А", "value": 10, "question": "Вопрос 10", "answer_text": "Ответ"},
        answer={},
    )
    create_task(
        conn,
        contest.id,
        2,
        payload={"category": "А", "value": 30, "question": "Вопрос 30", "answer_text": "Ответ"},
        answer={},
    )
    return contest


@pytest.fixture
def seeded_quiz(conn, event, teams, contest_quiz):
    run = start_run(conn, event.id)
    open_contest(conn, run, contest_quiz, [team.id for team in teams], now=time.time())
    run.state["quiz"] = {
        "questions": {task.id: "open" for task in list_tasks(conn, contest_quiz.id)},
        "chooser": teams[0].id,
        "fallback_chooser": teams[1].id,
        "current": None,
        "phase": "select",
        "think_deadline": None,
        "steal_deadline": None,
        "excluded": [],
        "buzz": None,
    }
    save_run(conn, run)
    return {"run": run, "contest": contest_quiz, "teams": teams, "event": event}


@pytest.fixture
def seeded_quiz_scored(conn, seeded_quiz):
    run = seeded_quiz["run"]
    contest = seeded_quiz["contest"]
    teams = seeded_quiz["teams"]
    set_computed(conn, run.id, contest.id, teams[0].id, 30, now=time.time())
    set_computed(conn, run.id, contest.id, teams[1].id, -20, now=time.time())
    set_computed(conn, run.id, contest.id, teams[2].id, 10, now=time.time())
    return seeded_quiz


@pytest.fixture
def contest_video(conn, event):
    contest = create_contest(conn, event.id, 3, 1, "video_question", "Видео-вопрос", 0, 0)
    for number in (1, 2, 3):
        create_task(
            conn,
            contest.id,
            number,
            payload={"video": f"/media/video{number}.mp4", "question": f"Вопрос {number}"},
            answer={"reference": f"Ответ {number}"},
        )
    return contest


@pytest.fixture
def seeded_video(conn, event, teams, contest_video):
    prior = create_contest(conn, event.id, 1, 1, "free_text", "Разминка", 0, 0)
    run = start_run(conn, event.id)
    leader = teams[1]
    set_computed(conn, run.id, prior.id, leader.id, 10, now=1900.0)
    open_contest(conn, run, contest_video, [team.id for team in teams], now=1900.0)
    start_video_for(conn, run, contest_video, now=1900.0)
    save_run(conn, run)
    return {"run": run, "contest": contest_video, "teams": teams, "leader": leader}


@pytest.fixture
def seeded_full(conn, event):
    teams = [create_team(conn, event.id, f"Команда {index}") for index in range(1, 9)]
    kinds = ("multi_choice3", "free_text", "single_choice", "quiz_board", "video_question")
    contests = []
    for index, kind in enumerate(kinds, start=1):
        contest = create_contest(conn, event.id, 1, index, kind, f"Конкурс {index}", 60, 420)
        if kind == "multi_choice3":
            payload, answer = {"statements": []}, {"correct": []}
        elif kind == "single_choice":
            payload, answer = {"options": []}, {"correct": "a"}
        elif kind == "free_text":
            payload, answer = {"prompt": "?"}, {"reference": "ответ"}
        elif kind == "quiz_board":
            payload = {"category": "А", "value": 10, "question": "?", "answer_text": "!"}
            answer = {}
        else:
            payload, answer = {"video": "/media/v.mp4", "question": "?"}, {"reference": "!"}
        create_task(conn, contest.id, 1, payload=payload, answer=answer)
        contests.append(contest)
    run = start_run(conn, event.id)
    leader = teams[4]
    for contest in contests:
        set_computed(conn, run.id, contest.id, leader.id, 10, now=1000.0)
    run.state["phase"] = "final"
    save_run(conn, run)
    return {
        "run": run,
        "event": event,
        "teams": teams,
        "contests": contests,
        "leader": leader,
    }


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def master_client(app, settings: Settings):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        response = await c.post("/master/login", data={"pin": settings.pin})
        assert response.status_code == 303
        yield c
