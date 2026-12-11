import time

from app.store.content import create_contest, create_task
from app.store.play import attempt_for, load_run, open_contest, start_run
from app.web.video_flow import open_answers, reveal
from app.web.views import snapshot


def test_video_assigns_one_task_to_all(conn, event, teams):
    contest = create_contest(conn, event.id, 3, 1, "video_question", "Видео", 120, 0)
    create_task(
        conn,
        contest.id,
        1,
        payload={"video": "/media/a.mp4", "question": "?"},
        answer={"reference": "A"},
    )
    create_task(
        conn,
        contest.id,
        2,
        payload={"video": "/media/b.mp4", "question": "?"},
        answer={"reference": "B"},
    )
    run = start_run(conn, event.id)
    run = open_contest(conn, run, contest, [team.id for team in teams], now=1000.0)
    assigned = {
        attempt_for(conn, run.id, contest.id, team.id)["task_id"] for team in teams
    }
    assert len(assigned) == 1
    assert run.state["work_deadline"] is None


def test_open_answers_sets_work_window_only(conn, seeded_video):
    run = seeded_video["run"]
    run.state["contest_deadline"] = 2000.0
    open_answers(run, 1000.0)
    assert run.state["video"]["answers_deadline"] == 1180.0
    assert run.state["work_deadline"] == 1180.0
    assert run.state["contest_deadline"] == 2000.0


def test_video_board_shows_reference_only_after_reveal(conn, seeded_video):
    run = seeded_video["run"]
    before = snapshot(conn, run, "screen")["board"]["video"]
    assert before["src"] == "/media/video1.mp4"
    assert before["reference"] is None
    reveal(run)
    after = snapshot(conn, run, "screen")["board"]["video"]
    assert after["revealed"] is True
    assert after["reference"] == "Ответ 1"
    team = seeded_video["teams"][0]
    team_board = snapshot(conn, run, "team", team_id=team.id)["board"]["video"]
    assert team_board["reference"] is None


def test_old_video_state_does_not_crash(conn, seeded_video):
    run = seeded_video["run"]
    run.state["video"] = {"order": [team.id for team in seeded_video["teams"]], "index": 0}
    assert snapshot(conn, run, "screen")["board"]["video"] is None


async def test_video_open_requires_exactly_one_task(master_client, conn, event):
    contest = create_contest(conn, event.id, 3, 1, "video_question", "Видео", 0, 0)
    response = await master_client.post(
        f"/master/contest/{contest.id}/open", follow_redirects=False
    )
    assert response.status_code == 400
    assert "одно задание" in response.text
    create_task(
        conn,
        contest.id,
        1,
        payload={"video": "/media/a.mp4", "question": "?"},
        answer={"reference": "!"},
    )
    create_task(
        conn,
        contest.id,
        2,
        payload={"video": "/media/b.mp4", "question": "?"},
        answer={"reference": "!"},
    )
    response = await master_client.post(
        f"/master/contest/{contest.id}/open", follow_redirects=False
    )
    assert response.status_code == 400


async def test_answers_open_simultaneously_for_180s(master_client, client, conn, seeded_video):
    before = time.time()
    await master_client.post("/master/video/open_answers", follow_redirects=False)
    after = time.time()
    run = load_run(conn, seeded_video["run"].id)
    deadline = run.state["work_deadline"]
    assert before + 180 <= deadline <= after + 180
    team = seeded_video["teams"][0]
    snap = snapshot(conn, run, "team", team_id=team.id)
    assert snap["my"]["deadline"] == deadline
    first = await client.post(f"/team/{team.id}/answer", json={"text": "декомпрессионная болезнь"})
    assert first.status_code == 200
    other = seeded_video["teams"][2]
    second = await client.post(f"/team/{other.id}/answer", json={"text": "тепловой удар"})
    assert second.status_code == 200


async def test_reveal_shows_reference(master_client, conn, seeded_video):
    await master_client.post("/master/video/reveal", follow_redirects=False)
    board = snapshot(conn, load_run(conn, seeded_video["run"].id), "screen")["board"]
    assert board["video"]["revealed"] is True
    assert board["video"]["reference"] == "Ответ 1"


async def test_answers_rejected_before_window(client, seeded_video):
    team = seeded_video["teams"][0]
    response = await client.post(f"/team/{team.id}/answer", json={"text": "рано"})
    assert response.status_code == 409


async def test_video_team_page_renders(client, seeded_video):
    team = seeded_video["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert page.status_code == 200
    assert "Видео" in page.text


async def test_video_review_page_renders(master_client, seeded_video):
    contest = seeded_video["contest"]
    page = await master_client.get(f"/master/contest/{contest.id}/review")
    assert page.status_code == 200
    assert "Показать эталон" in page.text
