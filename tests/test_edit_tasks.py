import pytest
from fastapi import HTTPException

from app.store.content import get_task, list_tasks, update_task
from app.store.play import attempt_for
from app.web.routes_config import _validate_task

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
            "no": str(task.no),
            "portrait": path,
            "statement_id": [""],
            "statement_text": ["A"],
            "correct": ["0"],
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


async def test_create_and_delete_task(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    before = len(list_tasks(conn, contest.id))
    await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "no": "4",
            "statement_id": [""],
            "statement_text": ["A"],
            "correct": ["0"],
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


async def test_tasks_page_shows_saved_statements(master_client, conn, seeded_c1):
    contest = seeded_c1["contest"]
    task = list_tasks(conn, contest.id)[0]
    update_task(
        conn,
        task.id,
        payload={"statements": [{"id": "s1", "text": "Уникальное утверждение"}]},
        answer={"correct": ["s1"]},
    )
    page = await master_client.get(f"/master/contests/{contest.id}/tasks")
    assert "Уникальное утверждение" in page.text


async def test_create_multi_choice_from_form(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    response = await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "no": "4",
            "note": "примечание",
            "portrait": "/media/p.png",
            "statement_id": ["", ""],
            "statement_text": ["Первое", "Второе"],
            "correct": ["0"],
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    task = next(t for t in list_tasks(conn, contest.id) if t.no == 4)
    assert task.payload["statements"] == [
        {"id": "s1", "text": "Первое"},
        {"id": "s2", "text": "Второе"},
    ]
    assert task.answer["correct"] == ["s1"]


async def test_update_multi_choice_preserves_ids_and_unknown_keys(master_client, conn, seeded_c1):
    task = list_tasks(conn, seeded_c1["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"statements": [{"id": "s7", "text": "A"}], "extra": 1},
        answer={"correct": ["s7"], "extra": 2},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": "1",
            "statement_id": ["s7"],
            "statement_text": ["A"],
            "correct": ["0"],
            "note": "",
            "portrait": "",
        },
        follow_redirects=False,
    )
    again = get_task(conn, task.id)
    assert again.payload["statements"] == [{"id": "s7", "text": "A"}]
    assert again.payload["extra"] == 1
    assert again.answer["extra"] == 2


async def test_free_text_from_form(master_client, conn, seeded_event):
    contest = seeded_event["c2"]
    await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "no": "2",
            "prompt": "Что это?",
            "images": "/media/a.png\n/media/b.png",
            "reference": "кетоацидоз",
        },
        follow_redirects=False,
    )
    task = next(t for t in list_tasks(conn, contest.id) if t.no == 2)
    assert task.payload == {"prompt": "Что это?", "images": ["/media/a.png", "/media/b.png"]}
    assert task.answer == {"reference": "кетоацидоз"}


async def test_empty_statement_rows_skipped(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "no": "5",
            "statement_text": ["A", "", ""],
            "statement_id": ["", "", ""],
            "correct": ["0"],
        },
        follow_redirects=False,
    )
    task = next(t for t in list_tasks(conn, contest.id) if t.no == 5)
    assert len(task.payload["statements"]) == 1


async def test_multi_choice_without_correct_rejected(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    response = await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={"no": "6", "statement_text": ["A"], "statement_id": [""]},
        follow_redirects=False,
    )
    assert response.status_code == 400


async def test_choice_forms_have_dynamic_rows(master_client, seeded_c1, seeded_c3):
    statements = await master_client.get(f"/master/contests/{seeded_c1['contest'].id}/tasks")
    assert 'data-row-add="statement"' in statements.text
    assert "Добавить утверждение" in statements.text
    assert "data-row-remove" in statements.text
    options = await master_client.get(f"/master/contests/{seeded_c3['contest'].id}/tasks")
    assert 'data-row-add="item"' in options.text
    assert "Добавить вариант" in options.text


async def test_ten_statements_from_form(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    texts = [f"Утверждение {index}" for index in range(10)]
    response = await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "no": "7",
            "statement_id": [""] * 10,
            "statement_text": texts,
            "correct": ["0", "1", "2"],
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    task = next(t for t in list_tasks(conn, contest.id) if t.no == 7)
    assert [item["text"] for item in task.payload["statements"]] == texts
    assert task.answer["correct"] == ["s1", "s2", "s3"]


async def test_five_options_from_form(master_client, conn, contest_c3):
    texts = ["A", "B", "C", "D", "E"]
    response = await master_client.post(
        f"/master/contests/{contest_c3.id}/tasks",
        data={"no": "2", "item_id": [""] * 5, "item_text": texts, "correct_index": "4"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    task = next(t for t in list_tasks(conn, contest_c3.id) if t.no == 2)
    assert [item["text"] for item in task.payload["items"]] == texts
    assert task.answer["correct"] == task.payload["items"][4]["id"]


async def test_single_choice_explanation_from_form(master_client, conn, contest_c3):
    response = await master_client.post(
        f"/master/contests/{contest_c3.id}/tasks",
        data={
            "no": "2",
            "prompt": "Пятый лишний?",
            "item_id": ["x", "y"],
            "item_text": ["Алкалоз", "Ацидоз"],
            "correct_index": "1",
            "explanation": "Ацидоз — единственный вариант с повышенной кислотностью.",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    task = next(t for t in list_tasks(conn, contest_c3.id) if t.no == 2)
    assert task.answer["explanation"] == "Ацидоз — единственный вариант с повышенной кислотностью."
    page = await master_client.get(f"/master/contests/{contest_c3.id}/tasks")
    assert "Ацидоз — единственный вариант с повышенной кислотностью." in page.text


async def test_single_choice_explanation_kept_when_absent_from_form(
    master_client, conn, contest_c3
):
    task = list_tasks(conn, contest_c3.id)[0]
    update_task(
        conn,
        task.id,
        payload={"items": [{"id": "i1", "text": "A"}, {"id": "i3", "text": "C"}]},
        answer={"correct": "i3", "explanation": "Сохранённое пояснение"},
    )
    response = await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "item_id": ["i1", "i3"],
            "item_text": ["A", "C"],
            "correct_index": "1",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert get_task(conn, task.id).answer["explanation"] == "Сохранённое пояснение"


async def test_free_text_hints_from_form(master_client, conn, seeded_event):
    contest = seeded_event["c2"]
    await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "no": "3",
            "prompt": "Где логика?",
            "images": "/media/a.png",
            "hints": "первая\n\nвторая\nтретья\nчетвёртая",
            "reference": "ответ",
        },
        follow_redirects=False,
    )
    task = next(t for t in list_tasks(conn, contest.id) if t.no == 3)
    assert task.payload["hints"] == ["первая", "вторая", "третья"]


async def test_free_text_update_replaces_hints_keeps_unknown(master_client, conn, seeded_c2):
    task = list_tasks(conn, seeded_c2["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"prompt": "Где логика?", "images": [], "hints": ["старая"], "extra": 1},
        answer={"reference": "ответ"},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "prompt": "Где логика?",
            "images": "",
            "hints": "новая\nвторая",
            "reference": "ответ",
        },
        follow_redirects=False,
    )
    saved = get_task(conn, task.id)
    assert saved.payload["hints"] == ["новая", "вторая"]
    assert saved.payload["extra"] == 1


async def test_free_text_update_removes_empty_hints(master_client, conn, seeded_c2):
    task = list_tasks(conn, seeded_c2["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"prompt": "Где логика?", "images": [], "hints": ["старая"]},
        answer={"reference": "ответ"},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "prompt": "Где логика?",
            "images": "",
            "hints": "",
            "reference": "ответ",
        },
        follow_redirects=False,
    )
    assert "hints" not in get_task(conn, task.id).payload


def test_free_text_hints_validation_limits_three():
    with pytest.raises(HTTPException):
        _validate_task("free_text", {"hints": ["a", "b", "c", "d"]}, {"reference": "x"})


async def test_multi_choice_explanation_from_form(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "no": "9",
            "statement_id": [""],
            "statement_text": ["A"],
            "correct": ["0"],
            "explanation": "Потому что так",
        },
        follow_redirects=False,
    )
    task = next(t for t in list_tasks(conn, contest.id) if t.no == 9)
    assert task.answer["explanation"] == "Потому что так"


async def test_multi_choice_explanation_kept_when_absent_from_form(
    master_client, conn, seeded_c1
):
    task = list_tasks(conn, seeded_c1["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"statements": [{"id": "s1", "text": "A"}]},
        answer={"correct": ["s1"], "explanation": "Сохранённое пояснение"},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "statement_id": ["s1"],
            "statement_text": ["A"],
            "correct": ["0"],
        },
        follow_redirects=False,
    )
    assert get_task(conn, task.id).answer["explanation"] == "Сохранённое пояснение"


async def test_multi_choice_empty_explanation_removed(master_client, conn, seeded_c1):
    task = list_tasks(conn, seeded_c1["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"statements": [{"id": "s1", "text": "A"}]},
        answer={"correct": ["s1"], "explanation": "Старое"},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "statement_id": ["s1"],
            "statement_text": ["A"],
            "correct": ["0"],
            "explanation": "",
        },
        follow_redirects=False,
    )
    assert "explanation" not in get_task(conn, task.id).answer


async def test_free_text_explanation_from_form(master_client, conn, seeded_event):
    contest = seeded_event["c2"]
    await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "no": "4",
            "prompt": "Где логика?",
            "images": "",
            "reference": "ответ",
            "explanation": "Потому что метаболизм",
        },
        follow_redirects=False,
    )
    task = next(t for t in list_tasks(conn, contest.id) if t.no == 4)
    assert task.answer["explanation"] == "Потому что метаболизм"


async def test_free_text_empty_explanation_removed(master_client, conn, seeded_c2):
    task = list_tasks(conn, seeded_c2["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"prompt": "Где логика?", "images": []},
        answer={"reference": "ответ", "explanation": "Старое"},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "prompt": "Где логика?",
            "images": "",
            "reference": "ответ",
            "explanation": "",
        },
        follow_redirects=False,
    )
    assert "explanation" not in get_task(conn, task.id).answer


async def test_free_text_explanation_kept_when_absent_from_form(master_client, conn, seeded_c2):
    task = list_tasks(conn, seeded_c2["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"prompt": "Где логика?", "images": []},
        answer={"reference": "ответ", "explanation": "Сохранённое пояснение"},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "prompt": "Где логика?",
            "images": "",
            "reference": "ответ",
        },
        follow_redirects=False,
    )
    assert get_task(conn, task.id).answer["explanation"] == "Сохранённое пояснение"


async def test_multi_choice_description_saved_and_shown(
    master_client, client, conn, seeded_event, seeded_c1
):
    contest = seeded_c1["contest"]
    team = seeded_c1["teams"][0]
    attempt = attempt_for(conn, seeded_c1["run"].id, contest.id, team.id)
    task = get_task(conn, attempt["task_id"])
    description = "Правила конкурса:\nвыберите три верных утверждения"
    response = await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "statement_id": ["s1"],
            "statement_text": ["Первое утверждение"],
            "correct": ["0"],
            "description": description,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert get_task(conn, task.id).payload["description"] == description
    master_page = await master_client.get(f"/master/contests/{contest.id}/tasks")
    assert 'name="description"' in master_page.text
    assert "Правила конкурса:" in master_page.text
    team_page = await client.get(f"/team/{team.id}")
    assert "Правила конкурса:" in team_page.text
    assert "выберите три верных утверждения" in team_page.text


async def test_multi_choice_description_kept_when_absent_from_form(
    master_client, conn, seeded_c1
):
    task = list_tasks(conn, seeded_c1["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={
            "statements": [{"id": "s1", "text": "A"}],
            "description": "Сохранённое описание",
        },
        answer={"correct": ["s1"]},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "statement_id": ["s1"],
            "statement_text": ["A"],
            "correct": ["0"],
        },
        follow_redirects=False,
    )
    assert get_task(conn, task.id).payload["description"] == "Сохранённое описание"
