from app.store.content import get_contest, update_contest


async def test_slides_saved(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={
            "title": contest.title,
            "slides_images": "/media/a.png\n\n/media/b.png",
            "slides_seconds": "5",
            "slides_loop": "on",
        },
        follow_redirects=False,
    )
    slides = get_contest(conn, contest.id).payload["slides"]
    assert slides == {"images": ["/media/a.png", "/media/b.png"], "seconds": 5, "loop": True}


async def test_voice_rows_saved_with_ids(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={
            "title": contest.title,
            "voice_id": ["", ""],
            "voice_text": ["Правила", "Начали"],
            "voice_src": ["/media/rules.mp3", ""],
        },
        follow_redirects=False,
    )
    voice = get_contest(conn, contest.id).payload["voice"]
    assert voice == [
        {"id": "voice-1", "text": "Правила", "src": "/media/rules.mp3"},
        {"id": "voice-2", "text": "Начали", "src": ""},
    ]


async def test_unknown_payload_keys_preserved(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    update_contest(conn, contest.id, payload={"extra": {"keep": 1}})
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "slides_images": "", "slides_seconds": "8"},
        follow_redirects=False,
    )
    assert get_contest(conn, contest.id).payload["extra"] == {"keep": 1}


async def test_zero_slide_seconds_rejected(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    response = await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "slides_images": "", "slides_seconds": "0"},
        follow_redirects=False,
    )
    assert response.status_code == 400
