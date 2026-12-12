from app.domain.media import media_kind
from app.store.content import get_task, list_tasks, update_task
from app.store.play import load_run
from app.web.views import snapshot


def test_media_kind_is_case_insensitive():
    assert media_kind("/media/PHOTO.JPG") == "image"
    assert media_kind("/media/CLIP.MOV") == "video"
    assert media_kind("/media/rules.mp3") is None


def _add_media(conn, contest, media):
    task = list_tasks(conn, contest.id)[1]
    update_task(
        conn,
        task.id,
        payload={**task.payload, "media": media},
    )
    return task


async def test_quiz_question_accepts_photo_and_video(master_client, conn, contest_quiz):
    response = await master_client.post(
        f"/master/contests/{contest_quiz.id}/tasks",
        data={
            "no": "3",
            "category": "Б",
            "value": "20",
            "question": "Что на фото?",
            "answer_text": "Ответ",
            "media": "/media/photo.png\n/media/clip.mp4",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    task = next(item for item in list_tasks(conn, contest_quiz.id) if item.no == 3)
    assert task.payload["media"] == ["/media/photo.png", "/media/clip.mp4"]


async def test_quiz_question_rejects_other_files(master_client, conn, contest_quiz):
    response = await master_client.post(
        f"/master/contests/{contest_quiz.id}/tasks",
        data={
            "no": "3",
            "category": "Б",
            "value": "20",
            "question": "Что это?",
            "answer_text": "Ответ",
            "media": "/media/rules.mp3",
        },
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert "только фото или видео" in response.text


async def test_quiz_inline_edit_keeps_media_when_not_in_form(master_client, conn, seeded_quiz):
    task = _add_media(conn, seeded_quiz["contest"], ["/media/photo.png"])
    response = await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "category": "А",
            "value": "10",
            "question": "Вопрос 10",
            "answer_text": "Ответ",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert get_task(conn, task.id).payload["media"] == ["/media/photo.png"]


async def test_quiz_inline_edit_replaces_media(master_client, conn, seeded_quiz):
    task = _add_media(conn, seeded_quiz["contest"], ["/media/photo.png"])
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "category": "А",
            "value": "10",
            "question": "Вопрос 10",
            "answer_text": "Ответ",
            "media": "/media/clip.mp4",
        },
        follow_redirects=False,
    )
    assert get_task(conn, task.id).payload["media"] == ["/media/clip.mp4"]


async def test_snapshot_marks_question_media_kind(client, conn, seeded_quiz):
    task = _add_media(
        conn,
        seeded_quiz["contest"],
        ["/media/photo.png", "/media/clip.mp4"],
    )
    team = seeded_quiz["teams"][0]
    await client.post(f"/team/{team.id}/quiz/select", json={"task_id": task.id})
    board = snapshot(conn, load_run(conn, seeded_quiz["run"].id), "screen")["board"]
    assert board["current"]["media"] == [
        {"path": "/media/photo.png", "kind": "image"},
        {"path": "/media/clip.mp4", "kind": "video"},
    ]


async def test_screen_and_team_show_question_media(client, master_client, conn, seeded_quiz):
    task = _add_media(conn, seeded_quiz["contest"], ["/media/photo.png", "/media/clip.mp4"])
    team = seeded_quiz["teams"][0]
    await client.post(f"/team/{team.id}/quiz/select", json={"task_id": task.id})
    screen = await client.get("/screen")
    assert "/media/photo.png" in screen.text
    assert "/media/clip.mp4" in screen.text
    team_page = await client.get(f"/team/{team.id}")
    assert "/media/photo.png" in team_page.text
    assert "/media/clip.mp4" in team_page.text
    master = await master_client.get(f"/master/contest/{seeded_quiz['contest'].id}/review")
    assert "/media/photo.png" in master.text
    assert "/media/clip.mp4" in master.text


async def test_screen_hides_question_media_after_answer(client, master_client, conn, seeded_quiz):
    task = _add_media(conn, seeded_quiz["contest"], ["/media/photo.png"])
    team = seeded_quiz["teams"][0]
    await client.post(f"/team/{team.id}/quiz/select", json={"task_id": task.id})
    await master_client.post(
        "/master/quiz/judge",
        data={"team_id": team.id, "correct": "1"},
        follow_redirects=False,
    )
    page = await client.get("/screen")
    assert "/media/photo.png" not in page.text


async def test_tasks_page_offers_question_media_upload(master_client, seeded_quiz):
    page = await master_client.get(f"/master/contests/{seeded_quiz['contest'].id}/tasks")
    assert 'name="media"' in page.text
    assert 'accept="image/*,video/*"' in page.text
