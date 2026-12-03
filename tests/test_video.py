import time

from app.store.play import load_run
from app.web.views import snapshot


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


async def test_video_queue_starts_with_leader(master_client, conn, seeded_video):
    await master_client.post("/master/video/next", follow_redirects=False)
    board = snapshot(conn, load_run(conn, seeded_video["run"].id), "screen")["board"]
    assert board["video"]["team_id"] == seeded_video["leader"].id


async def test_reveal_shows_reference_answers(master_client, conn, seeded_video):
    await master_client.post("/master/video/next", follow_redirects=False)
    await master_client.post("/master/video/reveal", follow_redirects=False)
    board = snapshot(conn, load_run(conn, seeded_video["run"].id), "screen")["board"]
    assert board["video"]["revealed"] is True
    assert board["video"]["answers"][0]["reference"]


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
    assert "Следующее видео" in page.text
