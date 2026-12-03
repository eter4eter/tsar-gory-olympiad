from app.store.content import update_task
from app.store.play import load_run
from app.web.views import snapshot


def _score(conn, run_id, contest_id, team_id):
    row = conn.execute(
        "SELECT computed FROM scores WHERE run_id = ? AND contest_id = ? AND team_id = ?",
        (run_id, contest_id, team_id),
    ).fetchone()
    return row["computed"] if row else None


async def test_freeze_blocks_recompute_until_recalc(
    master_client, conn, seeded_c1_answered
):
    contest = seeded_c1_answered["contest"]
    run = seeded_c1_answered["run"]
    team = seeded_c1_answered["team"]
    await master_client.post(f"/master/contest/{contest.id}/close", follow_redirects=False)
    await master_client.post(f"/master/contest/{contest.id}/confirm", follow_redirects=False)
    update_task(conn, seeded_c1_answered["task_id"], answer={"correct": ["x", "y", "z"]})
    await master_client.post(f"/master/contest/{contest.id}/close", follow_redirects=False)
    assert _score(conn, run.id, contest.id, team.id) == 3
    await master_client.post(f"/master/contest/{contest.id}/recalc", follow_redirects=False)
    assert _score(conn, run.id, contest.id, team.id) == -3


async def test_recalc_writes_audit(master_client, conn, seeded_c1_answered):
    contest = seeded_c1_answered["contest"]
    await master_client.post(f"/master/contest/{contest.id}/confirm", follow_redirects=False)
    await master_client.post(f"/master/contest/{contest.id}/recalc", follow_redirects=False)
    row = conn.execute("SELECT kind FROM audit ORDER BY id DESC LIMIT 1").fetchone()
    assert row["kind"] == "results_recalc"


async def test_csv_has_row_per_team_and_contest(master_client, seeded_full):
    response = await master_client.get("/master/results.csv")
    assert response.status_code == 200
    body = response.text.lstrip("\ufeff")
    assert body.splitlines()[0] == "team,contest,points"
    assert len(body.splitlines()) == 1 + 8 * 5


async def test_final_scene_names_the_winner(master_client, conn, seeded_full):
    run = load_run(conn, seeded_full["run"].id)
    board = snapshot(conn, run, "screen")["board"]
    assert board["standings"][0]["team_id"] == seeded_full["leader"].id
    assert board["winner"] == seeded_full["leader"].id


async def test_finish_sets_final_phase(master_client, conn, seeded_full):
    await master_client.post("/master/final", follow_redirects=False)
    assert load_run(conn, seeded_full["run"].id).state["phase"] == "final"


async def test_quiz_recalc_keeps_places(master_client, conn, seeded_quiz_scored):
    contest = seeded_quiz_scored["contest"]
    run = seeded_quiz_scored["run"]
    await master_client.post(f"/master/contest/{contest.id}/close", follow_redirects=False)
    await master_client.post(f"/master/contest/{contest.id}/confirm", follow_redirects=False)
    await master_client.post(f"/master/contest/{contest.id}/recalc", follow_redirects=False)
    board = snapshot(conn, load_run(conn, run.id), "screen")
    totals = {team["id"]: team["total"] for team in board["teams"]}
    assert totals[seeded_quiz_scored["teams"][0].id] == 8
    assert totals[seeded_quiz_scored["teams"][2].id] == 7


async def test_standings_hidden_before_final(conn, seeded_c1):
    board = snapshot(conn, load_run(conn, seeded_c1["run"].id), "screen")["board"]
    assert board.get("winner") is None
