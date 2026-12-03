from app.store.content import list_tasks
from app.store.play import (
    attempt_for,
    close_contest,
    extend,
    load_run,
    open_contest,
    save_draft,
    save_run,
    start_run,
    submit,
    team_deadline,
)


def test_open_assigns_and_close_keeps_draft(conn, event, teams, contest_c1):
    run = start_run(conn, event.id)
    run = open_contest(conn, run, contest_c1, [t.id for t in teams], now=1000.0)
    assert run.state["phase"] == "work"
    assert run.state["work_deadline"] == 1120.0
    assignment = attempt_for(conn, run.id, contest_c1.id, teams[0].id)
    assert assignment["task_id"] in {t.id for t in list_tasks(conn, contest_c1.id)}
    save_draft(
        conn,
        run,
        contest_c1.id,
        teams[0].id,
        assignment["task_id"],
        {"selected": ["a", "b"]},
        now=1050.0,
    )
    run = close_contest(conn, run, now=1121.0)
    kept = attempt_for(conn, run.id, contest_c1.id, teams[0].id)
    assert kept["submitted"] is True
    assert kept["answer"] == {"selected": ["a", "b"]}


def test_late_submit_rejected(conn, event, teams, contest_c1):
    run = start_run(conn, event.id)
    run = open_contest(conn, run, contest_c1, [t.id for t in teams], now=1000.0)
    task_id = attempt_for(conn, run.id, contest_c1.id, teams[0].id)["task_id"]
    assert submit(conn, run, contest_c1.id, teams[0].id, task_id, {"selected": []}, 1200.0) is False


def test_extension_keeps_one_team_open(conn, event, teams, contest_c1):
    run = start_run(conn, event.id)
    run = open_contest(conn, run, contest_c1, [t.id for t in teams], now=1000.0)
    run = extend(conn, run, 60, team_id=teams[0].id, now=1100.0)
    assert team_deadline(run, teams[0].id) == 1180.0
    assert team_deadline(run, teams[1].id) == 1120.0


def test_run_survives_restart(conn, event, teams, contest_c1):
    run = start_run(conn, event.id)
    run = open_contest(conn, run, contest_c1, [t.id for t in teams], now=1000.0)
    save_run(conn, run)
    again = load_run(conn, run.id)
    assert again.state["phase"] == "work" and again.state["work_deadline"] == 1120.0
