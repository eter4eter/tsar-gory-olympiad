import time

from app.store.content import get_contest, list_tasks, update_contest
from app.store.play import find_run, load_run, save_run
from app.store.teams import list_teams
from app.web.views import snapshot


async def _save_settings(master_client, **values):
    response = await master_client.post(
        "/master/settings", data=values, follow_redirects=False
    )
    assert response.status_code == 303


def _add_payload(conn, contest, **payload):
    update_contest(conn, contest.id, payload={**(contest.payload or {}), **payload})
    return get_contest(conn, contest.id)


async def test_settings_page_saves_result_audio(master_client, conn):
    page = await master_client.get("/master/settings")
    for name in ("results_audio", "round_results_audio", "final_audio"):
        assert f'name="{name}"' in page.text
    await _save_settings(
        master_client,
        results_audio="/media/results.mp3",
        round_results_audio="/media/round1.mp3\n/media/round2.ogg",
        final_audio="/media/final.wav",
    )
    page = await master_client.get("/master/settings")
    assert "/media/results.mp3" in page.text
    assert "/media/round1.mp3" in page.text
    assert "/media/final.wav" in page.text


async def test_results_buttons_play_audio_together_with_results(
    master_client, client, conn, seeded_open
):
    await _save_settings(
        master_client,
        results_audio="/media/res1.mp3\n/media/res2.ogg",
        round_results_audio="/media/round.mp3",
    )
    response = await master_client.post(
        "/master/scene", data={"phase": "results"}, follow_redirects=False
    )
    assert response.status_code == 303
    run = find_run(conn, seeded_open["event"].id)
    assert run.state["phase"] == "results"
    assert run.state["sound"]["stage"] == "results"
    assert run.state["sound"]["srcs"] == ["/media/res1.mp3", "/media/res2.ogg"]
    snap = snapshot(conn, run, "screen")
    assert snap["phase"] == "results"
    assert snap["sound"]["srcs"] == ["/media/res1.mp3", "/media/res2.ogg"]
    page = await client.get("/screen")
    assert 'data-role="results"' in page.text
    assert 'data-role="sound-audio"' in page.text
    assert 'data-srcs="/media/res1.mp3|/media/res2.ogg"' in page.text

    response = await master_client.post(
        "/master/scene", data={"phase": "round_results"}, follow_redirects=False
    )
    assert response.status_code == 303
    run = load_run(conn, run.id)
    assert run.state["phase"] == "round_results"
    assert run.state["sound"]["stage"] == "round_results"
    assert run.state["sound"]["srcs"] == ["/media/round.mp3"]
    page = await client.get("/screen")
    assert 'data-role="results"' in page.text
    assert 'data-srcs="/media/round.mp3"' in page.text


async def test_contest_results_audio_overrides_settings_for_results_scene(
    master_client, conn, seeded_open
):
    await _save_settings(master_client, results_audio="/media/global.mp3")
    contest = _add_payload(
        conn,
        seeded_open["c1"],
        results_audio=["/media/c1a.mp3", "/media/c1b.ogg"],
    )
    response = await master_client.post(
        "/master/scene", data={"phase": "results"}, follow_redirects=False
    )
    assert response.status_code == 303
    run = find_run(conn, seeded_open["event"].id)
    assert run.state["contest_id"] == contest.id
    assert run.state["sound"]["stage"] == "results"
    assert run.state["sound"]["srcs"] == ["/media/c1a.mp3", "/media/c1b.ogg"]


async def test_final_button_plays_audio_together_with_final_results(
    master_client, client, conn, seeded_open
):
    await _save_settings(master_client, final_audio="/media/final.mp3")
    response = await master_client.post("/master/final", follow_redirects=False)
    assert response.status_code == 303
    run = find_run(conn, seeded_open["event"].id)
    assert run.state["phase"] == "final"
    assert run.state["sound"]["stage"] == "final"
    assert run.state["sound"]["srcs"] == ["/media/final.mp3"]
    page = await client.get("/screen")
    assert 'data-role="results"' in page.text
    assert 'data-srcs="/media/final.mp3"' in page.text


async def test_results_without_audio_still_shows_results(
    master_client, conn, seeded_open
):
    await _save_settings(master_client, results_audio="")
    response = await master_client.post(
        "/master/scene", data={"phase": "results"}, follow_redirects=False
    )
    assert response.status_code == 303
    run = find_run(conn, seeded_open["event"].id)
    assert run.state["phase"] == "results"
    assert run.state.get("sound") is None


async def test_settings_page_saves_start_pause_resume_audio(master_client, conn):
    page = await master_client.get("/master/settings")
    assert page.status_code == 200
    for name in ("start_audio", "pause_audio", "resume_audio"):
        assert f'name="{name}"' in page.text
    await _save_settings(
        master_client,
        start_audio="/media/start1.mp3\n/media/start2.ogg",
        pause_audio="/media/pause.mp3",
        resume_audio="/media/resume.wav",
    )
    page = await master_client.get("/master/settings")
    assert "/media/start1.mp3" in page.text
    assert "/media/pause.mp3" in page.text
    assert "/media/resume.wav" in page.text
    bad = await master_client.post(
        "/master/settings",
        data={"pause_audio": "/media/not-audio.png"},
        follow_redirects=False,
    )
    assert bad.status_code == 400
    assert "аудио — файл" in bad.text


async def test_start_olympiad_button_plays_multiple_start_audio_with_orion(
    master_client, client, conn, seeded_event
):
    await _save_settings(
        master_client,
        start_audio="/media/start1.mp3\n/media/start2.ogg",
    )
    console = await master_client.get("/master")
    assert "Начать олимпиаду" in console.text
    assert 'action="/master/olympiad/start"' in console.text

    response = await master_client.post(
        "/master/olympiad/start", follow_redirects=False
    )
    assert response.status_code == 303
    run = find_run(conn, seeded_event["event"].id)
    assert run is not None
    assert run.state["phase"] == "idle"
    assert run.state["audio"]["stage"] == "start"
    assert run.state["audio"]["srcs"] == ["/media/start1.mp3", "/media/start2.ogg"]
    audio_key = run.state["audio"]["key"]

    snap = snapshot(conn, run, "screen")
    assert snap["audio"]["srcs"] == ["/media/start1.mp3", "/media/start2.ogg"]
    screen = await client.get("/screen")
    assert 'data-srcs="/media/start1.mp3|/media/start2.ogg"' in screen.text
    assert "/static/img/crystal_orbit_talking.svg" in screen.text
    team = seeded_event["teams"][0]
    team_page = await client.get(f"/team/{team.id}")
    assert 'data-srcs="/media/start1.mp3|/media/start2.ogg"' in team_page.text
    assert "/static/img/crystal_orbit_talking.svg" in team_page.text

    finished = await client.post(
        "/screen/audio/finished", json={"key": audio_key, "stage": "start"}
    )
    assert finished.status_code == 200
    run = load_run(conn, run.id)
    assert run.state["audio"] is None
    assert run.state["phase"] == "idle"


async def test_start_olympiad_without_audio_creates_idle_run(
    master_client, conn, seeded_event
):
    response = await master_client.post(
        "/master/olympiad/start", follow_redirects=False
    )
    assert response.status_code == 303
    run = find_run(conn, seeded_event["event"].id)
    assert run is not None
    assert run.state["phase"] == "idle"
    assert run.state["audio"] is None


async def test_pause_and_resume_play_sounds_and_pause_shows_loader(
    master_client, client, conn, seeded_open
):
    await _save_settings(
        master_client,
        pause_audio="/media/pause1.mp3\n/media/pause2.mp3",
        resume_audio="/media/resume.mp3",
    )
    contest = seeded_open["c1"]
    team = seeded_open["teams"][0]
    response = await master_client.post(
        f"/master/contest/{contest.id}/pause", follow_redirects=False
    )
    assert response.status_code == 303
    run = find_run(conn, seeded_open["event"].id)
    assert run.state["sound"]["stage"] == "pause"
    assert run.state["sound"]["srcs"] == ["/media/pause1.mp3", "/media/pause2.mp3"]
    assert snapshot(conn, run, "screen")["paused"] is True
    assert snapshot(conn, run, "screen")["sound"]["srcs"] == [
        "/media/pause1.mp3",
        "/media/pause2.mp3",
    ]

    paused = await client.get(f"/team/{team.id}")
    assert 'data-role="loader"' in paused.text
    assert "Завершить досрочно" not in paused.text
    assert 'data-role="sound-audio"' in paused.text
    assert 'data-srcs="/media/pause1.mp3|/media/pause2.mp3"' in paused.text

    screen = await client.get("/screen")
    assert 'data-role="loader"' in screen.text
    assert 'data-role="sound-audio"' in screen.text
    assert 'data-srcs="/media/pause1.mp3|/media/pause2.mp3"' in screen.text

    await master_client.post(
        f"/master/contest/{contest.id}/resume", follow_redirects=False
    )
    run = load_run(conn, run.id)
    assert run.state["sound"]["stage"] == "resume"
    assert run.state["sound"]["srcs"] == ["/media/resume.mp3"]
    assert run.state["paused_remaining"] is None
    resumed = await client.get(f"/team/{team.id}")
    assert "Завершить досрочно" in resumed.text
    assert 'data-role="loader"' not in resumed.text

    page = await client.get("/screen")
    assert 'data-role="loader"' not in page.text


async def test_contest_closing_audio_plays_before_correct_answers(
    master_client, client, conn, seeded_c2
):
    contest = _add_payload(
        conn,
        seeded_c2["contest"],
        outro_audio=["/media/end1.mp3", "/media/end2.ogg"],
    )
    response = await master_client.post(
        f"/master/contest/{contest.id}/close", follow_redirects=False
    )
    assert response.status_code == 303
    run = find_run(conn, seeded_c2["event"].id)
    assert run.state["phase"] == "outro"
    assert run.state["audio"]["stage"] == "outro"
    assert run.state["audio"]["srcs"] == ["/media/end1.mp3", "/media/end2.ogg"]
    audio_key = run.state["audio"]["key"]
    snap = snapshot(conn, run, "screen")
    assert snap["audio"]["stage"] == "outro"
    assert snap["audio"]["srcs"] == ["/media/end1.mp3", "/media/end2.ogg"]

    team = seeded_c2["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert "кетоацидоз" not in page.text
    assert 'data-role="main-scene"' in page.text
    assert 'data-srcs="/media/end1.mp3|/media/end2.ogg"' in page.text
    assert "/static/img/crystal_orbit_talking.svg" in page.text
    screen = await client.get("/screen")
    assert 'data-srcs="/media/end1.mp3|/media/end2.ogg"' in screen.text

    finished = await client.post(
        "/screen/audio/finished",
        json={"key": audio_key, "stage": "outro", "contest_id": contest.id},
    )
    assert finished.status_code == 200
    run = load_run(conn, run.id)
    assert run.state["phase"] == "collect"
    assert run.state["audio"] is None
    page = await client.get(f"/team/{team.id}")
    assert "кетоацидоз" in page.text


async def test_quiz_correct_and_partial_audio_delay_until_finished(
    master_client, client, conn, seeded_quiz
):
    contest = _add_payload(
        conn,
        seeded_quiz["contest"],
        quiz_correct_audio=["/media/correct1.mp3", "/media/correct2.ogg"],
        quiz_partial_audio=["/media/partial1.mp3", "/media/partial2.ogg"],
    )
    teams = seeded_quiz["teams"]
    run = seeded_quiz["run"]
    _, question_30 = list_tasks(conn, contest.id)
    await client.post(
        f"/team/{teams[0].id}/quiz/select", json={"task_id": question_30.id}
    )
    await master_client.post(
        "/master/quiz/judge",
        data={"team_id": teams[0].id, "correct": "1"},
        follow_redirects=False,
    )
    run = load_run(conn, run.id)
    assert run.state["audio"]["stage"] == "quiz"
    assert run.state["audio"]["srcs"] == ["/media/correct1.mp3", "/media/correct2.ogg"]
    assert run.state["quiz"]["phase"] == "think"
    key = run.state["audio"]["key"]
    finished = await client.post("/screen/audio/finished", json={"key": key, "stage": "quiz"})
    assert finished.status_code == 200
    run = load_run(conn, run.id)
    assert run.state["audio"] is None
    assert run.state["quiz"]["phase"] == "select"
    assert run.state["quiz"]["questions"][question_30.id] == "closed"

    # Partial answer audio also delays applying the closed/question state.
    question_10 = next(
        q for q in list_tasks(conn, contest.id) if q.payload.get("value") == 10
    )
    await client.post(
        f"/team/{teams[0].id}/quiz/select",
        json={"task_id": question_10.id},
    )
    await master_client.post(
        "/master/quiz/judge",
        data={"team_id": teams[0].id, "correct": "partial", "manual": "5"},
        follow_redirects=False,
    )
    run = load_run(conn, run.id)
    assert run.state["audio"]["srcs"] == ["/media/partial1.mp3", "/media/partial2.ogg"]
    key = run.state["audio"]["key"]
    finished = await client.post("/screen/audio/finished", json={"key": key, "stage": "quiz"})
    assert finished.status_code == 200
    run = load_run(conn, run.id)
    assert run.state["quiz"]["phase"] == "finished"
    assert run.state["quiz"]["questions"][question_10.id] == "closed"
    assert run.state["audio"] is None


async def test_quiz_wrong_audio_is_personalized_for_next_answering_team(
    master_client, client, conn, seeded_quiz
):
    contest = seeded_quiz["contest"]
    teams = seeded_quiz["teams"]
    contest = _add_payload(
        conn,
        contest,
        quiz_wrong_audio={
            teams[1].id: ["/media/wrong2a.mp3", "/media/wrong2b.ogg"],
            teams[2].id: ["/media/wrong3.mp3"],
        },
    )
    run = seeded_quiz["run"]
    _, question_30 = list_tasks(conn, contest.id)
    await client.post(
        f"/team/{teams[0].id}/quiz/select", json={"task_id": question_30.id}
    )
    await master_client.post(
        "/master/quiz/judge",
        data={"team_id": teams[0].id, "correct": "0"},
        follow_redirects=False,
    )
    run = load_run(conn, run.id)
    assert run.state["quiz"]["phase"] == "steal"
    assert run.state["audio"] is None

    await client.post(f"/team/{teams[2].id}/buzz")
    run = load_run(conn, run.id)
    assert run.state["audio"]["stage"] == "quiz"
    assert run.state["audio"]["srcs"] == ["/media/wrong3.mp3"]
    assert run.state["quiz"]["phase"] == "steal"
    key = run.state["audio"]["key"]
    blocked = await client.post(f"/team/{teams[1].id}/buzz")
    assert blocked.status_code == 409
    finished = await client.post("/screen/audio/finished", json={"key": key, "stage": "quiz"})
    assert finished.status_code == 200
    run = load_run(conn, run.id)
    assert run.state["audio"] is None
    assert run.state["quiz"]["phase"] == "answering"
    assert run.state["quiz"]["buzz"] == teams[2].id

    await master_client.post(
        "/master/quiz/judge",
        data={"team_id": teams[2].id, "correct": "0"},
        follow_redirects=False,
    )
    run = load_run(conn, run.id)
    assert run.state["quiz"]["phase"] == "steal"
    assert run.state["audio"] is None
    await client.post(f"/team/{teams[1].id}/buzz")
    run = load_run(conn, run.id)
    assert run.state["audio"]["srcs"] == ["/media/wrong2a.mp3", "/media/wrong2b.ogg"]
    key = run.state["audio"]["key"]
    await client.post("/screen/audio/finished", json={"key": key, "stage": "quiz"})
    run = load_run(conn, run.id)
    assert run.state["quiz"]["phase"] == "answering"
    assert run.state["quiz"]["buzz"] == teams[1].id


async def test_stale_audio_finished_key_does_not_stop_new_audio(
    master_client, client, conn, seeded_event
):
    await _save_settings(master_client, start_audio="/media/start.mp3")
    await master_client.post("/master/olympiad/start", follow_redirects=False)
    run = find_run(conn, seeded_event["event"].id)
    old_key = run.state["audio"]["key"]
    run.state["audio"] = {
        "srcs": ["/media/new.mp3"],
        "stage": "start",
        "started_at": time.time(),
        "key": "new-key",
        "contest_id": None,
    }
    save_run(conn, run)
    ignored = await client.post(
        "/screen/audio/finished", json={"key": old_key, "stage": "start"}
    )
    assert ignored.status_code == 200
    run = load_run(conn, run.id)
    assert run.state["audio"]["key"] == "new-key"


async def test_contests_page_saves_closing_and_quiz_audio_fields(
    master_client, conn, seeded_full
):
    page = await master_client.get("/master/contests")
    assert 'name="outro_audio"' in page.text
    assert 'name="results_audio"' in page.text
    assert 'name="quiz_correct_audio"' in page.text
    assert 'name="quiz_partial_audio"' in page.text
    teams = list_teams(conn, seeded_full["event"].id)
    for team in teams:
        assert f'name="quiz_wrong_audio_{team.id}"' in page.text
    quiz = next(c for c in seeded_full["contests"] if c.kind == "quiz_board")
    response = await master_client.post(
        f"/master/contests/{quiz.id}",
        data={
            "title": quiz.title,
            "work_seconds": str(quiz.work_seconds or 0),
            "round_no": str(quiz.round_no),
            "order_no": str(quiz.order_no),
            "outro_audio": "/media/end.mp3\n/media/end2.mp3",
            "results_audio": "/media/results1.mp3\n/media/results2.ogg",
            "quiz_correct_audio": "/media/ok.mp3",
            "quiz_partial_audio": "/media/part.mp3\n/media/part2.mp3",
            f"quiz_wrong_audio_{teams[0].id}": "/media/team1a.mp3\n/media/team1b.mp3",
            f"quiz_wrong_audio_{teams[1].id}": "/media/team2.mp3",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    saved = get_contest(conn, quiz.id)
    assert saved.payload["outro_audio"] == ["/media/end.mp3", "/media/end2.mp3"]
    assert saved.payload["results_audio"] == ["/media/results1.mp3", "/media/results2.ogg"]
    assert saved.payload["quiz_correct_audio"] == ["/media/ok.mp3"]
    assert saved.payload["quiz_partial_audio"] == ["/media/part.mp3", "/media/part2.mp3"]
    assert saved.payload["quiz_wrong_audio"] == {
        teams[0].id: ["/media/team1a.mp3", "/media/team1b.mp3"],
        teams[1].id: ["/media/team2.mp3"],
    }
    response = await master_client.post(
        f"/master/contests/{quiz.id}",
        data={
            "title": quiz.title,
            "work_seconds": str(quiz.work_seconds or 0),
            "round_no": str(quiz.round_no),
            "order_no": str(quiz.order_no),
            "outro_audio": "",
            "results_audio": "",
            "quiz_correct_audio": "",
            "quiz_partial_audio": "",
            f"quiz_wrong_audio_{teams[0].id}": "",
            f"quiz_wrong_audio_{teams[1].id}": "",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    saved = get_contest(conn, quiz.id)
    for key in (
        "outro_audio",
        "results_audio",
        "quiz_correct_audio",
        "quiz_partial_audio",
        "quiz_wrong_audio",
    ):
        assert key not in saved.payload
