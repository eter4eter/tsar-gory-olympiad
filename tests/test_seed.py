from app.db import connect, init_db
from app.store.content import list_contests, list_tasks
from app.store.events import create_event, list_events
from app.store.teams import list_teams
from scripts.seed_demo import seed_demo


def test_seed_creates_full_event(tmp_path):
    path = tmp_path / "db.sqlite3"
    init_db(path)
    conn = connect(path)
    event_id = seed_demo(conn)
    assert len(list_teams(conn, event_id)) == 8
    assert [contest.kind for contest in list_contests(conn, event_id)] == [
        "multi_choice3",
        "free_text",
        "single_choice",
        "quiz_board",
        "video_question",
    ]
    assert all(list_tasks(conn, contest.id) for contest in list_contests(conn, event_id))
    video = next(
        contest for contest in list_contests(conn, event_id) if contest.kind == "video_question"
    )
    assert len(list_tasks(conn, video.id)) == 1


def test_seed_is_idempotent(tmp_path):
    path = tmp_path / "db.sqlite3"
    init_db(path)
    conn = connect(path)
    first = seed_demo(conn)
    second = seed_demo(conn)
    assert first == second
    assert len(list_events(conn)) == 1
    assert len(list_teams(conn, first)) == 8


def test_seed_does_not_touch_foreign_event(tmp_path):
    path = tmp_path / "db.sqlite3"
    init_db(path)
    conn = connect(path)
    create_event(conn, "Настоящая олимпиада", "2026-12-20")
    assert seed_demo(conn) is None
    assert [event.name for event in list_events(conn)] == ["Настоящая олимпиада"]
