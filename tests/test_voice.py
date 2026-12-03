from app.store.play import load_run
from app.web.views import snapshot


async def test_play_and_stop_voice(master_client, conn, seeded_c1_with_voice):
    run = seeded_c1_with_voice["run"]
    await master_client.post(
        "/master/voice/play", data={"line_id": "rules"}, follow_redirects=False
    )
    snap = snapshot(conn, load_run(conn, run.id), "screen", now=100.0)
    assert snap["voice"]["line_id"] == "rules"
    assert snap["voice"]["src"].endswith(".mp3")
    assert snap["voice"]["text"] == "Правила конкурса"
    await master_client.post("/master/voice/stop", follow_redirects=False)
    assert snapshot(conn, load_run(conn, run.id), "screen", now=101.0)["voice"] is None


async def test_unknown_voice_line_rejected(master_client, seeded_c1_with_voice):
    response = await master_client.post(
        "/master/voice/play", data={"line_id": "нет такой"}, follow_redirects=False
    )
    assert response.status_code == 404


async def test_screen_has_voice_player(master_client, seeded_c1_with_voice):
    page = await master_client.get("/screen")
    assert page.status_code == 200
    assert 'data-role="voice"' in page.text
    assert 'data-role="unlock"' in page.text


async def test_review_lists_voice_lines(master_client, seeded_c1_with_voice):
    contest = seeded_c1_with_voice["contest"]
    page = await master_client.get(f"/master/contest/{contest.id}/review")
    assert page.status_code == 200
    assert "Правила конкурса" in page.text
