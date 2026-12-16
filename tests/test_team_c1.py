import httpx

from app.store.play import attempt_for
from app.store.teams import create_team, update_team


async def test_c1_flow(client, seeded_c1, conn):
    team = seeded_c1["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert page.status_code == 200 and "Исправленному верить" in page.text
    r = await client.post(f"/team/{team.id}/answer", json={"selected": ["a", "b", "c"]})
    assert r.status_code == 200
    r = await client.post(f"/team/{team.id}/finish")
    assert r.status_code == 200
    saved = attempt_for(conn, seeded_c1["run"].id, seeded_c1["contest"].id, team.id)
    assert saved["submitted"] is True


async def test_c1_rejects_four_selected(client, seeded_c1):
    team = seeded_c1["teams"][0]
    r = await client.post(f"/team/{team.id}/answer", json={"selected": ["a", "b", "c", "d"]})
    assert r.status_code == 400


async def test_team_without_assignment_renders_page(client, conn, seeded_open):
    team = create_team(conn, seeded_open["event"].id, "Новая команда")
    page = await client.get(f"/team/{team.id}")
    assert page.status_code == 200
    assert "Исправленному верить" in page.text


async def test_pause_blocks_team_answer(master_client, client, seeded_open):
    contest = seeded_open["c1"]
    await master_client.post(f"/master/contest/{contest.id}/pause", follow_redirects=False)
    team = seeded_open["teams"][0]
    response = await client.post(f"/team/{team.id}/answer", json={"selected": []})
    assert response.status_code == 409


async def test_pause_hides_task_and_resume_returns_it(master_client, client, seeded_open):
    contest = seeded_open["c1"]
    team = seeded_open["teams"][0]
    before = await client.get(f"/team/{team.id}")
    assert "Завершить досрочно" in before.text
    await master_client.post(f"/master/contest/{contest.id}/pause", follow_redirects=False)
    paused = await client.get(f"/team/{team.id}")
    assert "Пауза" in paused.text
    assert "Завершить досрочно" not in paused.text
    await master_client.post(f"/master/contest/{contest.id}/resume", follow_redirects=False)
    resumed = await client.get(f"/team/{team.id}")
    assert "Завершить досрочно" in resumed.text


async def test_bare_team_url_resolves_by_ip(app, conn, seeded_c1):
    team = seeded_c1["teams"][0]
    update_team(conn, team.id, machine_ip="10.0.0.11")
    transport = httpx.ASGITransport(app=app, client=("10.0.0.11", 5000))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ip_client:
        page = await ip_client.get("/team", follow_redirects=True)
    assert page.status_code == 200 and team.name in page.text
    assert str(page.url).endswith(f"/team/{team.id}")
