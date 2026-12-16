import time
from pathlib import Path

from app.domain.media import audio_kind
from app.store.content import get_contest, update_contest
from app.store.play import find_run, load_run
from app.web.views import snapshot

ROOT = Path(__file__).resolve().parents[1]


def test_audio_kind_is_case_insensitive_and_separate_from_question_media():
    assert audio_kind("/media/intro.MP3") == "audio"
    assert audio_kind("/media/intro.png") is None


def _add_audio(conn, contest, srcs=("/media/intro.mp3", "/media/rules2.ogg")):
    if isinstance(srcs, str):
        srcs = [srcs]
    update_contest(conn, contest.id, payload={**(contest.payload or {}), "audio": list(srcs)})
    return get_contest(conn, contest.id)


async def test_contests_page_has_audio_upload_for_all_contest_kinds(
    master_client, seeded_full
):
    page = await master_client.get("/master/contests")
    assert page.status_code == 200
    assert page.text.count('name="audio"') >= len(seeded_full["contests"])
    assert 'accept="audio/*"' in page.text
    assert 'data-media-append="1"' in page.text
    assert "Аудио правил" in page.text


async def test_contest_audio_list_saved_and_removed_for_all_contest_kinds(
    master_client, conn, seeded_full
):
    for contest in seeded_full["contests"]:
        data = {
            "title": contest.title,
            "work_seconds": str(contest.work_seconds or 0),
            "round_no": str(contest.round_no),
            "order_no": str(contest.order_no),
            "audio": "/media/intro.mp3\n/media/rules2.ogg",
        }
        saved = await master_client.post(
            f"/master/contests/{contest.id}", data=data, follow_redirects=False
        )
        assert saved.status_code == 303, contest.kind
        assert get_contest(conn, contest.id).payload["audio"] == [
            "/media/intro.mp3",
            "/media/rules2.ogg",
        ], contest.kind
        removed = await master_client.post(
            f"/master/contests/{contest.id}",
            data={**data, "audio": ""},
            follow_redirects=False,
        )
        assert removed.status_code == 303, contest.kind
        assert "audio" not in get_contest(conn, contest.id).payload, contest.kind


async def test_contest_audio_rejects_non_audio_file(master_client, seeded_full):
    contest = seeded_full["contests"][0]
    response = await master_client.post(
        f"/master/contests/{contest.id}",
        data={
            "title": contest.title,
            "work_seconds": str(contest.work_seconds or 0),
            "round_no": str(contest.round_no),
            "order_no": str(contest.order_no),
            "audio": "/media/picture.png",
        },
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert "аудио — файл" in response.text


async def test_open_with_audio_waits_for_all_audio_finish_before_work(
    master_client, client, conn, seeded_event
):
    contest = _add_audio(conn, seeded_event["c2"])
    response = await master_client.post(
        f"/master/contest/{contest.id}/open", follow_redirects=False
    )
    assert response.status_code == 303
    run = find_run(conn, seeded_event["event"].id)
    assert run.state["phase"] == "audio"
    snap = snapshot(conn, run, "screen")
    assert snap["phase"] == "audio"
    assert snap["work_remaining"] == 0
    assert snap["contest"]["audio"]["srcs"] == [
        "/media/intro.mp3",
        "/media/rules2.ogg",
    ]

    team = seeded_event["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert 'data-role="contest-audio"' in page.text
    assert 'data-srcs="/media/intro.mp3|/media/rules2.ogg"' in page.text
    assert 'data-audio-kind="free_text"' in page.text
    assert "/static/img/orion_animation_smooth.webp" in page.text
    assert "Что это?" not in page.text
    blocked = await client.post(f"/team/{team.id}/answer", json={"text": "рано"})
    assert blocked.status_code == 409

    screen = await client.get("/screen")
    assert 'data-role="contest-audio"' in screen.text
    assert 'data-srcs="/media/intro.mp3|/media/rules2.ogg"' in screen.text
    assert "/static/img/orion_animation_smooth.webp" in screen.text

    before = time.time()
    finished = await client.post(
        "/screen/audio/finished", json={"contest_id": contest.id}
    )
    after = time.time()
    assert finished.status_code == 200
    run = load_run(conn, run.id)
    assert run.state["phase"] == "work"
    assert before + 120 <= run.state["work_deadline"] <= after + 120
    assert snapshot(conn, run, "screen")["contest"]["audio"] is None

    team_page = await client.get(f"/team/{team.id}")
    assert "Что это?" in team_page.text
    deadline = run.state["work_deadline"]
    again = await client.post("/screen/audio/finished", json={"contest_id": contest.id})
    assert again.status_code == 200
    assert load_run(conn, run.id).state["work_deadline"] == deadline


async def test_open_accepts_legacy_single_audio_string(master_client, conn, seeded_event):
    contest = seeded_event["c2"]
    update_contest(
        conn,
        contest.id,
        payload={**(contest.payload or {}), "audio": "/media/legacy.mp3"},
    )
    await master_client.post(f"/master/contest/{contest.id}/open", follow_redirects=False)
    run = find_run(conn, seeded_event["event"].id)
    assert run.state["phase"] == "audio"
    assert run.state["audio"]["srcs"] == ["/media/legacy.mp3"]


async def test_audio_finish_starts_quiz_board(
    master_client, client, conn, event, teams, contest_quiz
):
    _add_audio(conn, contest_quiz)
    await master_client.post(
        f"/master/contest/{contest_quiz.id}/open", follow_redirects=False
    )
    run = find_run(conn, event.id)
    assert run.state["phase"] == "audio"
    assert run.state["quiz"] is None

    finished = await client.post(
        "/screen/audio/finished", json={"contest_id": contest_quiz.id}
    )
    assert finished.status_code == 200
    run = load_run(conn, run.id)
    assert run.state["phase"] == "work"
    assert run.state["quiz"] is not None


async def test_audio_asset_is_served_and_popup_has_no_background(client):
    asset = await client.get("/static/img/orion_animation_smooth.webp")
    assert asset.status_code == 200
    assert len(asset.content) > 100
    css = (ROOT / "app/static/audio.css").read_text(encoding="utf-8")
    popup = css.split(".contest-audio-popup {", 1)[1].split("}", 1)[0]
    assert "position: fixed;" in popup
    assert "left:" in popup
    assert "bottom:" in popup
    assert "background: transparent;" in popup
    assert "box-shadow: none;" in popup
    assert "border: none;" in popup
    screens = [
        (ROOT / "app/templates/screen/base.html").read_text(encoding="utf-8"),
        (ROOT / "app/templates/team/base.html").read_text(encoding="utf-8"),
    ]
    assert all("/static/audio.css" in page for page in screens)
    screen_js = (ROOT / "app/static/screen.js").read_text(encoding="utf-8")
    assert "ContestAudio" in screen_js
    audio_js = (ROOT / "app/static/contest-audio.js").read_text(encoding="utf-8")
    assert "/screen/audio/finished" in audio_js
    assert "audioEl.onended" in audio_js
    assert "sources" in audio_js
    scene_css = (ROOT / "app/static/scene.css").read_text(encoding="utf-8")
    assert '[data-phase="audio"] .main-scene { display: block; }' in scene_css


async def test_audio_keeps_enlarged_contest_planet_intro_until_finished():
    js = (ROOT / "app/static/screen.js").read_text(encoding="utf-8")
    assert "function startAudioIntro(kind, animate = true)" in js
    assert "startAudioIntro(state.contest.kind, !initial);" in js
    assert "function clearAudioIntro()" in js
    assert "clearAudioIntro();" in js
    team_js = (ROOT / "app/static/team-scene.js").read_text(encoding="utf-8")
    assert "INTRO_SCALE = 2.6" in team_js
    assert "document.body.dataset.audioKind" in team_js


async def test_audio_is_ignored_for_contests_without_audio(master_client, conn, seeded_event):
    contest = seeded_event["c2"]
    response = await master_client.post(
        f"/master/contest/{contest.id}/open", follow_redirects=False
    )
    assert response.status_code == 303
    run = find_run(conn, seeded_event["event"].id)
    assert run.state["phase"] == "work"
    assert snapshot(conn, run, "screen")["contest"]["audio"] is None
