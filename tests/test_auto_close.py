import time

from app.store.play import (
    last_audit,
    load_run,
    open_contest,
    score_for,
    start_run,
)


def _open(conn, event, contest, teams):
    run = start_run(conn, event.id)
    open_contest(conn, run, contest, [team.id for team in teams], now=time.time())
    return run


async def _finish(client, run, contest, team):
    answer = await client.post(
        f"/team/{team.id}/answer", json={"selected": ["a"]}
    )
    assert answer.status_code == 200
    finished = await client.post(f"/team/{team.id}/finish")
    assert finished.status_code == 200


async def test_auto_close_when_every_team_finished(client, conn, event, teams, contest_c1):
    run = _open(conn, event, contest_c1, teams)
    for team in teams:
        await _finish(client, run, contest_c1, team)

    closed = load_run(conn, run.id)
    assert closed.state["phase"] == "collect"
    assert all(score_for(conn, run.id, contest_c1.id, team.id) is not None for team in teams)
    entry = last_audit(conn)
    assert entry["kind"] == "contest_close"
    assert entry["actor"] == "system"
    assert entry["payload"] == {"contest_id": contest_c1.id, "auto": True}


async def test_contest_stays_open_while_someone_is_working(
    client, conn, event, teams, contest_c1
):
    run = _open(conn, event, contest_c1, teams)
    await _finish(client, run, contest_c1, teams[0])
    await _finish(client, run, contest_c1, teams[1])

    open_run = load_run(conn, run.id)
    assert open_run.state["phase"] == "work"
    assert score_for(conn, run.id, contest_c1.id, teams[2].id) is None


async def test_console_has_live_timer_hooks(master_client, seeded_open):
    page = await master_client.get("/master")
    assert page.status_code == 200
    assert 'data-role="work-remaining"' in page.text
    assert 'data-role="contest-remaining"' not in page.text
