from app.store.content import update_contest
from app.store.play import find_run
from app.web.views import snapshot


async def test_review_score_buttons_run_from_zero_to_max(master_client, seeded_c2):
    contest = seeded_c2["contest"]
    page = await master_client.get(f"/master/contest/{contest.id}/review")
    order = [page.text.index(f'data-points="{point}"') for point in range(7)]
    assert order == sorted(order)


async def test_review_score_buttons_follow_configured_max(master_client, conn, seeded_c2):
    contest = seeded_c2["contest"]
    update_contest(conn, contest.id, rubric={"allowed": [4, 2, 0]})
    page = await master_client.get(f"/master/contest/{contest.id}/review")
    order = [page.text.index(f'data-points="{point}"') for point in range(5)]
    assert order == sorted(order)
    assert 'data-points="5"' not in page.text


async def test_video_review_score_buttons_run_from_zero_to_max(master_client, seeded_video):
    contest = seeded_video["contest"]
    page = await master_client.get(f"/master/contest/{contest.id}/review")
    order = [page.text.index(f'data-points="{point}"') for point in range(6)]
    assert order == sorted(order)


async def test_review_page_follows_new_answers(client, master_client, conn, seeded_c2):
    contest = seeded_c2["contest"]
    team = seeded_c2["teams"][0]
    page = await master_client.get(f"/master/contest/{contest.id}/review")
    assert f'data-review-contest="{contest.id}"' in page.text
    assert "data-review-version=" in page.text
    run = find_run(conn, seeded_c2["event"].id)
    before = snapshot(conn, run, "master")["review"]["version"]
    await client.post(f"/team/{team.id}/answer", json={"text": "кетоацидоз"})
    after = snapshot(conn, find_run(conn, seeded_c2["event"].id), "master")["review"]
    assert after["contest_id"] == contest.id
    assert after["version"] != before
