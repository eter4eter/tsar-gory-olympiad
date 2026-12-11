MP3 = b"ID3" + b"0" * 64


async def test_audio_upload_and_serving(master_client):
    response = await master_client.post(
        "/master/media", files={"file": ("rules.mp3", MP3, "audio/mpeg")}
    )
    assert response.status_code == 200
    path = response.json()["path"]
    served = await master_client.get(path)
    assert served.status_code == 200 and served.content == MP3


async def test_media_page_lists_files(master_client):
    upload = await master_client.post(
        "/master/media", files={"file": ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png")}
    )
    name = upload.json()["path"].rsplit("/", 1)[-1]
    page = await master_client.get("/master/media")
    assert page.status_code == 200 and name in page.text


async def test_upload_form_redirects(master_client, settings):
    response = await master_client.post(
        "/master/media/upload",
        files={"file": ("rules.mp3", MP3, "audio/mpeg")},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert any(path.suffix == ".mp3" for path in settings.media_dir.iterdir())
