from app.store.content import get_contest, list_contests
from app.store.play import start_run
from app.store.teams import get_team, list_teams


async def test_create_and_reorder_teams(master_client, conn, seeded_event):
    event_id = seeded_event["event"].id
    await master_client.post(
        "/master/teams",
        data={"name": "НОВАЯ", "faculty": "1 факультет"},
        follow_redirects=False,
    )
    assert list_teams(conn, event_id)[-1].name == "НОВАЯ"
    first, second = seeded_event["teams"][0].id, seeded_event["teams"][1].id
    await master_client.post(
        "/master/teams/reorder", data={"order": f"{second},{first}"}, follow_redirects=False
    )
    assert [team.id for team in list_teams(conn, event_id)][:2] == [second, first]


async def test_edit_contest_timings(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={
            "title": "Исправленному верить",
            "work_seconds": "150",
            "contest_seconds": "420",
            "rubric": "{}",
        },
        follow_redirects=False,
    )
    assert list_contests(conn, seeded_event["event"].id)[0].work_seconds == 150


async def test_edit_team_fields(master_client, conn, seeded_event):
    team = seeded_event["teams"][0]
    await master_client.post(
        f"/master/teams/{team.id}",
        data={"name": "ПЕРЕИМЕНОВАНА", "color": "#ff0000", "machine_ip": "10.0.0.5"},
        follow_redirects=False,
    )
    again = get_team(conn, team.id)
    assert (again.name, again.color, again.machine_ip) == ("ПЕРЕИМЕНОВАНА", "#ff0000", "10.0.0.5")


async def test_bad_rubric_json_rejected(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    response = await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": "Разбор", "rubric": "{не json"},
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert get_contest(conn, contest.id).title != "Разбор"


async def test_delete_contest(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    await master_client.post(f"/master/contests/{contest.id}/delete", follow_redirects=False)
    assert get_contest(conn, contest.id) is None


async def test_delete_team_blocked_after_start(master_client, conn, seeded_event):
    start_run(conn, seeded_event["event"].id)
    team = seeded_event["teams"][0]
    response = await master_client.post(
        f"/master/teams/{team.id}/delete", follow_redirects=False
    )
    assert response.status_code == 409
    assert get_team(conn, team.id) is not None


async def test_edit_pages_render(master_client, seeded_event):
    teams = await master_client.get("/master/teams")
    assert teams.status_code == 200 and seeded_event["teams"][0].name in teams.text
    contests = await master_client.get("/master/contests")
    assert contests.status_code == 200 and seeded_event["c1"].title in contests.text
