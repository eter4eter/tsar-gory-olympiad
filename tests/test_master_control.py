from app.store.play import find_run, load_run, team_deadline
from app.web.views import snapshot


async def test_open_starts_work_and_close_stops(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    r = await master_client.post(f"/master/contest/{contest.id}/open", follow_redirects=False)
    assert r.status_code == 303
    run = find_run(conn, seeded_event["event"].id)
    snap = snapshot(conn, run, "screen")
    assert snap["phase"] == "work" and 118 <= snap["work_remaining"] <= 120
    await master_client.post(f"/master/contest/{contest.id}/close", follow_redirects=False)
    again = snapshot(conn, load_run(conn, run.id), "screen")
    assert again["phase"] == "collect"


async def test_extend_one_team(master_client, conn, seeded_open):
    contest = seeded_open["c1"]
    team = seeded_open["teams"][0]
    await master_client.post(
        f"/master/contest/{contest.id}/extend",
        data={"seconds": "60", "team_id": team.id},
        follow_redirects=False,
    )
    assert team_deadline(load_run(conn, seeded_open["run"].id), team.id) == 1180.0


async def test_only_console_follows_run_phase(master_client, seeded_c1):
    console = await master_client.get("/master")
    assert 'data-phase="work"' in console.text
    assert "data-follow-phase" in console.text
    contests = await master_client.get("/master/contests")
    assert "data-follow-phase" not in contests.text
    tasks = await master_client.get(f"/master/contests/{seeded_c1['contest'].id}/tasks")
    assert "data-follow-phase" not in tasks.text


async def test_console_team_scores_sorted_by_points(master_client, seeded_quiz_scored):
    teams = seeded_quiz_scored["teams"]
    page = await master_client.get("/master")
    table = page.text.split('data-role="team-scores"', 1)[1]
    order = [table.index(team.name) for team in (teams[0], teams[2], teams[1])]
    assert order == sorted(order)
