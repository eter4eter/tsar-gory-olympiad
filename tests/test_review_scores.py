from app.store.content import update_contest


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
