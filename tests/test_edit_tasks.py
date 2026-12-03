import json

from app.store.content import list_tasks

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


async def test_upload_png_and_reference_from_task(master_client, conn, settings, seeded_c1):
    contest = seeded_c1["contest"]
    task = list_tasks(conn, contest.id)[0]
    files = {"file": ("portrait.png", PNG, "image/png")}
    response = await master_client.post("/master/media", files=files)
    assert response.status_code == 200
    path = response.json()["path"]
    assert path.startswith("/media/")
    assert (settings.media_dir / path.rsplit("/", 1)[-1]).exists()
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "payload": json.dumps({"portrait": path, "statements": []}),
            "answer": json.dumps({"correct": []}),
        },
        follow_redirects=False,
    )
    assert list_tasks(conn, contest.id)[0].payload["portrait"] == path


async def test_upload_rejects_html(master_client):
    files = {"file": ("x.html", b"<script>", "text/html")}
    response = await master_client.post("/master/media", files=files)
    assert response.status_code == 400
    disguised = {"file": ("x.html", b"<script>", "image/png")}
    assert (await master_client.post("/master/media", files=disguised)).status_code == 400


async def test_media_is_served(master_client):
    upload = await master_client.post("/master/media", files={"file": ("a.png", PNG, "image/png")})
    path = upload.json()["path"]
    served = await master_client.get(path)
    assert served.status_code == 200
    assert served.content == PNG


async def test_bad_task_json_rejected(master_client, conn, seeded_c1):
    contest = seeded_c1["contest"]
    task = list_tasks(conn, contest.id)[0]
    response = await master_client.post(
        f"/master/tasks/{task.id}", data={"payload": "{oops"}, follow_redirects=False
    )
    assert response.status_code == 400


async def test_create_and_delete_task(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    before = len(list_tasks(conn, contest.id))
    await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "payload": json.dumps({"statements": []}),
            "answer": json.dumps({"correct": []}),
        },
        follow_redirects=False,
    )
    tasks = list_tasks(conn, contest.id)
    assert len(tasks) == before + 1
    created = tasks[-1]
    await master_client.post(f"/master/tasks/{created.id}/delete", follow_redirects=False)
    assert all(task.id != created.id for task in list_tasks(conn, contest.id))


async def test_tasks_page_renders(master_client, seeded_c1):
    contest = seeded_c1["contest"]
    page = await master_client.get(f"/master/contests/{contest.id}/tasks")
    assert page.status_code == 200
    assert "Задания" in page.text
