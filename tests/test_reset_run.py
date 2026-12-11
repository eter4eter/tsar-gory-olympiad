from app.store.content import get_task, list_tasks
from app.store.play import find_run, last_audit, score_for, set_computed


async def test_reset_removes_run_and_scores(master_client, conn, seeded_open):
    run, contest = seeded_open["run"], seeded_open["c1"]
    team = seeded_open["teams"][0]
    set_computed(conn, run.id, contest.id, team.id, 5, now=1000.0)
    response = await master_client.post("/master/run/reset", follow_redirects=False)
    assert response.status_code == 303
    assert find_run(conn, seeded_open["event"].id) is None
    assert score_for(conn, run.id, contest.id, team.id) is None
    assert last_audit(conn)["kind"] == "run_reset"


async def test_reset_keeps_content_and_allows_task_delete(master_client, conn, seeded_open):
    contest = seeded_open["c1"]
    task = list_tasks(conn, contest.id)[0]
    blocked = await master_client.post(f"/master/tasks/{task.id}/delete", follow_redirects=False)
    assert blocked.status_code == 409
    await master_client.post("/master/run/reset", follow_redirects=False)
    allowed = await master_client.post(f"/master/tasks/{task.id}/delete", follow_redirects=False)
    assert allowed.status_code == 303
    assert get_task(conn, task.id) is None


async def test_reset_without_run_is_404(master_client, seeded_event):
    response = await master_client.post("/master/run/reset", follow_redirects=False)
    assert response.status_code == 404
