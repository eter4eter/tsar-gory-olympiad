from app.store.content import create_contest, create_task, get_task, list_tasks
from app.store.play import open_contest, start_run


async def test_tasks_pages_render_for_each_kind(master_client, seeded_full):
    for contest in seeded_full["contests"]:
        page = await master_client.get(f"/master/contests/{contest.id}/tasks")
        assert page.status_code == 200, contest.kind


async def test_single_choice_legacy_options_shown_and_converted(
    master_client, client, conn, event, teams
):
    contest = create_contest(conn, event.id, 1, 9, "single_choice", "Опции", 60, 300)
    task = create_task(
        conn,
        contest.id,
        1,
        payload={"options": [{"id": "a", "text": "Алкалоз"}]},
        answer={"correct": "a"},
    )
    run = start_run(conn, event.id)
    open_contest(conn, run, contest, [t.id for t in teams], now=1000.0)
    page = await client.get(f"/team/{teams[0].id}")
    assert "Алкалоз" in page.text
    response = await master_client.post(
        f"/master/tasks/{task.id}",
        data={"no": "1", "item_id": ["a"], "item_text": ["Алкалоз"], "correct_index": "0"},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    again = get_task(conn, task.id)
    assert again.payload["items"] == [{"id": "a", "text": "Алкалоз"}]
    assert "options" not in again.payload


async def test_quiz_board_from_form(master_client, conn, contest_quiz):
    await master_client.post(
        f"/master/contests/{contest_quiz.id}/tasks",
        data={
            "no": "3",
            "category": "Б",
            "value": "20",
            "question": "Вопрос?",
            "answer_text": "Ответ",
        },
        follow_redirects=False,
    )
    task = next(t for t in list_tasks(conn, contest_quiz.id) if t.no == 3)
    assert task.payload == {
        "category": "Б",
        "value": 20,
        "question": "Вопрос?",
        "answer_text": "Ответ",
    }


async def test_video_task_from_form_and_second_rejected(master_client, conn, event):
    contest = create_contest(conn, event.id, 3, 1, "video_question", "Видео", 0, 0)
    data = {"no": "1", "video": "/media/v.mp4", "question": "?", "reference": "!"}
    first = await master_client.post(
        f"/master/contests/{contest.id}/tasks", data=data, follow_redirects=False
    )
    assert first.status_code == 303
    page = await master_client.get(f"/master/contests/{contest.id}/tasks")
    assert "Добавить задание" not in page.text
    second = await master_client.post(
        f"/master/contests/{contest.id}/tasks", data=data, follow_redirects=False
    )
    assert second.status_code == 409
