from app.web.views import snapshot


def test_team_view_hides_other_answers(conn, run, teams, two_attempts):
    snap = snapshot(conn, run, "team", team_id=teams[0].id, now=1050.0)
    assert set(snap["my"]) == {"team_id", "answer", "deadline", "task", "submitted"}
    assert "attempts" not in snap


def test_snapshot_carries_deadline_and_server_clock(conn, run, two_attempts):
    snap = snapshot(conn, run, "screen", now=1050.0)
    assert snap["server_now"] == 1050.0
    assert snap["work_remaining"] == 70
