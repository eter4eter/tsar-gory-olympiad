from app.store.play import attempt_for


async def test_text_draft_survives_reload(client, seeded_c2):
    team = seeded_c2["teams"][0]
    await client.post(f"/team/{team.id}/answer", json={"text": "кетоацидоз"})
    page = await client.get(f"/team/{team.id}")
    assert "кетоацидоз" in page.text


async def test_text_after_deadline_is_409(client, seeded_c2_expired, conn):
    team = seeded_c2_expired["teams"][0]
    r = await client.post(f"/team/{team.id}/answer", json={"text": "поздно"})
    assert r.status_code == 409
    saved = attempt_for(conn, seeded_c2_expired["run"].id, seeded_c2_expired["contest"].id, team.id)
    assert saved["answer"]["text"] == "кетоацидоз"


async def test_single_choice(client, seeded_c3, conn):
    team = seeded_c3["teams"][0]
    await client.post(f"/team/{team.id}/answer", json={"selected": "i3"})
    saved = attempt_for(conn, seeded_c3["run"].id, seeded_c3["contest"].id, team.id)
    assert saved["answer"] == {"selected": "i3"}
