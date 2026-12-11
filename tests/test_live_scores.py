import time

from app.store.play import open_contest, score_for, start_run
from app.web.views import snapshot


def _open(conn, event, contest, teams):
    run = start_run(conn, event.id)
    open_contest(conn, run, contest, [team.id for team in teams], now=time.time())
    return run


async def test_multi_choice_score_appears_on_answer(client, conn, event, teams, contest_c1):
    run = _open(conn, event, contest_c1, teams)
    team = teams[0]
    response = await client.post(f"/team/{team.id}/answer", json={"selected": ["a"]})
    assert response.status_code == 200
    score = score_for(conn, run.id, contest_c1.id, team.id)
    assert score is not None and score["computed"] == -1


async def test_single_choice_score_appears_on_answer(client, conn, event, teams, contest_c3):
    run = _open(conn, event, contest_c3, teams)
    team = teams[0]
    await client.post(f"/team/{team.id}/answer", json={"selected": "i3"})
    score = score_for(conn, run.id, contest_c3.id, team.id)
    assert score is not None and score["computed"] == 4


async def test_master_console_totals_update(
    master_client, client, conn, event, teams, contest_c3
):
    _open(conn, event, contest_c3, teams)
    team = teams[0]
    await client.post(f"/team/{team.id}/answer", json={"selected": "i3"})
    page = await master_client.get("/master")
    assert f'data-team="{team.id}"' in page.text
    assert ">4<" in page.text


async def test_team_page_hides_scores(client, conn, seeded_c1):
    team = seeded_c1["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert "team-score" not in page.text
    snap = snapshot(conn, seeded_c1["run"], "team", team_id=team.id)
    assert snap["teams"] == []


async def test_contest_has_no_overall_time(master_client, seeded_event):
    contest = seeded_event["c1"]
    assert not hasattr(contest, "contest_seconds")
    page = await master_client.get("/master/contests")
    assert 'name="contest_seconds"' not in page.text
    console = await master_client.get("/master")
    assert 'data-role="contest-remaining"' not in console.text
