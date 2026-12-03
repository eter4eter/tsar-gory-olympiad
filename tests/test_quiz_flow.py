from app.store.content import list_tasks
from app.store.play import load_run
from app.web.views import snapshot, totals


async def test_full_question_cycle(client, master_client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    run = seeded_quiz["run"]
    contest = seeded_quiz["contest"]
    _, question_30 = list_tasks(conn, contest.id)
    r = await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question_30.id})
    assert r.status_code == 200
    board = snapshot(conn, load_run(conn, run.id), "screen")["board"]
    assert board["current"]["text"].startswith("Вопрос")
    await master_client.post(
        "/master/quiz/judge", data={"team_id": teams[0].id, "correct": "0"}, follow_redirects=False
    )
    await client.post(f"/team/{teams[1].id}/buzz")
    await client.post(f"/team/{teams[2].id}/buzz")
    assert snapshot(conn, load_run(conn, run.id), "master")["board"]["quiz"]["buzz"] == teams[1].id
    await master_client.post(
        "/master/quiz/judge", data={"team_id": teams[1].id, "correct": "1"}, follow_redirects=False
    )
    totals_now = totals(conn, load_run(conn, run.id))
    assert totals_now[teams[1].id] == 30
    assert totals_now[teams[0].id] == -30


async def test_buzz_outside_steal_ignored(client, seeded_quiz):
    r = await client.post(f"/team/{seeded_quiz['teams'][1].id}/buzz")
    assert r.status_code == 409


async def test_screen_snapshot_hides_quiz_answer(client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    run = seeded_quiz["run"]
    question = list_tasks(conn, seeded_quiz["contest"].id)[1]
    await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question.id})
    current = load_run(conn, run.id)
    screen = snapshot(conn, current, "screen")
    assert screen["board"]["current"]["text"].startswith("Вопрос")
    assert screen["board"]["current"]["answer"] is None
    master = snapshot(conn, current, "master")
    assert master["board"]["current"]["answer"]
    team = snapshot(conn, current, "team", team_id=teams[0].id)
    assert "answer_text" not in (team["my"]["task"]["payload"] or {})


async def test_quiz_pages_render(client, master_client, seeded_quiz):
    teams = seeded_quiz["teams"]
    contest = seeded_quiz["contest"]
    page = await client.get(f"/team/{teams[0].id}")
    assert page.status_code == 200
    assert "Выбирайте вопрос" in page.text
    master = await master_client.get(f"/master/contest/{contest.id}/review")
    assert master.status_code == 200
    screen = await client.get("/screen")
    assert screen.status_code == 200
    assert 'data-role="quiz"' in screen.text


async def test_quiz_close_converts_to_places(master_client, conn, seeded_quiz_scored):
    teams = seeded_quiz_scored["teams"]
    run = seeded_quiz_scored["run"]
    contest = seeded_quiz_scored["contest"]
    await master_client.post(f"/master/contest/{contest.id}/close", follow_redirects=False)
    again = load_run(conn, run.id)
    assert totals(conn, again)[teams[0].id] == 8
    assert totals(conn, again)[teams[2].id] == 7
    assert totals(conn, again)[teams[1].id] == 0
