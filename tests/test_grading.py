import pytest

from app.domain.scoring import manual_points
from app.store.play import last_audit, score_for


async def test_c1_autoscore_and_override(master_client, conn, seeded_c1_answered):
    contest = seeded_c1_answered["contest"]
    team = seeded_c1_answered["team"]
    run_id = seeded_c1_answered["run"].id
    await master_client.post(f"/master/contest/{contest.id}/close", follow_redirects=False)
    assert score_for(conn, run_id, contest.id, team.id)["computed"] == 3
    await master_client.post(
        f"/master/score/{contest.id}/{team.id}",
        data={"value": "1", "reason": "техническая неисправность"},
        follow_redirects=False,
    )
    row = score_for(conn, run_id, contest.id, team.id)
    assert (row["computed"], row["override"], row["reason"]) == (
        3,
        1,
        "техническая неисправность",
    )
    assert last_audit(conn)["kind"] == "score_override"


def test_manual_rubric_values(conn, run, contest_c2):
    assert manual_points(contest_c2, 6) == 6
    assert manual_points(contest_c2, 3) == 3
    assert manual_points(contest_c2, 0) == 0
    with pytest.raises(ValueError):
        manual_points(contest_c2, 5)
