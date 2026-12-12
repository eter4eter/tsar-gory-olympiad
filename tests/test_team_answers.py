from app.store.content import update_task
from app.store.play import attempt_for


async def _finish_all(client, conn, run, contest, teams):
    for team in teams:
        attempt = attempt_for(conn, run.id, contest.id, team.id)
        if attempt is not None:
            await client.post(f"/team/{team.id}/answer", json={"selected": ["a"]})
        await client.post(f"/team/{team.id}/finish")


async def test_team_sees_correct_answers_after_all_finish(client, conn, seeded_c1):
    teams = seeded_c1["teams"]
    run = seeded_c1["run"]
    contest = seeded_c1["contest"]
    attempt = attempt_for(conn, run.id, contest.id, teams[0].id)
    update_task(
        conn,
        attempt["task_id"],
        payload={
            "statements": [
                {"id": "a", "text": "Верное утверждение"},
                {"id": "b", "text": "Неверное утверждение"},
            ]
        },
        answer={"correct": ["a"]},
    )
    await _finish_all(client, conn, run, contest, teams)
    page = await client.get(f"/team/{teams[0].id}")
    assert "Верное утверждение" in page.text
    assert "Неверное утверждение" in page.text
    assert "Завершить досрочно" not in page.text


async def test_team_sees_reference_after_contest(client, conn, seeded_c2):
    teams = seeded_c2["teams"]
    for team in teams:
        await client.post(f"/team/{team.id}/finish")
    page = await client.get(f"/team/{teams[0].id}")
    assert "кетоацидоз" in page.text


async def test_answers_replaced_when_next_contest_starts(master_client, client, seeded_event):
    teams = seeded_event["teams"]
    first = seeded_event["c1"]
    second = seeded_event["c2"]
    await master_client.post(f"/master/contest/{first.id}/open", follow_redirects=False)
    for team in teams:
        await client.post(f"/team/{team.id}/answer", json={"selected": ["a"]})
        await client.post(f"/team/{team.id}/finish")
    answers = await client.get(f"/team/{teams[0].id}")
    assert "Конкурс завершён" in answers.text
    await master_client.post(f"/master/contest/{second.id}/open", follow_redirects=False)
    next_task = await client.get(f"/team/{teams[0].id}")
    assert "Что это?" in next_task.text
    assert "Конкурс завершён" not in next_task.text
