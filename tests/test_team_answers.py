from pathlib import Path

from app.store.content import list_tasks, update_task
from app.store.play import attempt_for


async def _finish_all(client, conn, run, contest, teams):
    for team in teams:
        attempt = attempt_for(conn, run.id, contest.id, team.id)
        if attempt is not None:
            await client.post(f"/team/{team.id}/answer", json={"selected": ["a"]})
        await client.post(f"/team/{team.id}/finish")


async def test_team_sees_correct_answers_after_all_finish(client, conn, seeded_c1):
    teams = seeded_c1["teams"]
    run = seeded_c1["run"]
    contest = seeded_c1["contest"]
    attempt = attempt_for(conn, run.id, contest.id, teams[0].id)
    update_task(
        conn,
        attempt["task_id"],
        payload={
            "statements": [
                {"id": "a", "text": "Верное утверждение"},
                {"id": "b", "text": "Неверное утверждение"},
            ]
        },
        answer={"correct": ["a"]},
    )
    await _finish_all(client, conn, run, contest, teams)
    page = await client.get(f"/team/{teams[0].id}")
    assert "Верное утверждение" in page.text
    assert "Неверное утверждение" in page.text
    assert "Завершить досрочно" not in page.text
    assert "Конкурс завершён" not in page.text


async def test_answers_mark_correct_green_and_selected_wrong_red(client, conn, seeded_c1):
    teams = seeded_c1["teams"]
    run = seeded_c1["run"]
    contest = seeded_c1["contest"]
    attempt = attempt_for(conn, run.id, contest.id, teams[0].id)
    update_task(
        conn,
        attempt["task_id"],
        payload={
            "statements": [
                {"id": "a", "text": "Верное утверждение"},
                {"id": "b", "text": "Выбранное неверное"},
                {"id": "c", "text": "Невыбранное неверное"},
            ]
        },
        answer={"correct": ["a"]},
    )
    for team in teams:
        selected = ["b"] if team.id == teams[0].id else ["a"]
        await client.post(f"/team/{team.id}/answer", json={"selected": selected})
        await client.post(f"/team/{team.id}/finish")
    page = await client.get(f"/team/{teams[0].id}")
    assert 'class="statement answer-right"' in page.text
    assert 'class="statement answer-wrong"' in page.text
    assert page.text.count('class="statement answer-wrong"') == 1


async def test_single_choice_marks_correct_green_and_selected_wrong_red(client, conn, seeded_c3):
    teams = seeded_c3["teams"]
    contest = seeded_c3["contest"]
    task = list_tasks(conn, contest.id)[0]
    update_task(
        conn,
        task.id,
        payload={
            "prompt": "Пятый лишний?",
            "items": [{"id": "i1", "text": "Алкалоз"}, {"id": "i3", "text": "Ацидоз"}],
        },
        answer={"correct": "i3"},
    )
    for team in teams:
        selected = "i1" if team.id == teams[0].id else "i3"
        await client.post(f"/team/{team.id}/answer", json={"selected": selected})
        await client.post(f"/team/{team.id}/finish")
    page = await client.get(f"/team/{teams[0].id}")
    assert 'class="option answer-right"' in page.text
    assert 'class="option answer-wrong"' in page.text
    assert page.text.count('class="option answer-wrong"') == 1


async def test_multi_choice_task_uses_three_column_layout(client, conn, seeded_c1):
    teams = seeded_c1["teams"]
    run = seeded_c1["run"]
    contest = seeded_c1["contest"]
    attempt = attempt_for(conn, run.id, contest.id, teams[0].id)
    update_task(
        conn,
        attempt["task_id"],
        payload={
            "note": "Примечание к заданию",
            "portrait": "/media/portrait.png",
            "statements": [{"id": "a", "text": "Утверждение"}],
        },
        answer={"correct": ["a"]},
    )
    page = await client.get(f"/team/{teams[0].id}")
    assert 'class="task-layout task-layout-photo task-layout-text"' in page.text
    assert 'class="task-hero"' not in page.text
    assert page.text.index('class="task-photo"') < page.text.index('class="task-text"')
    assert page.text.index('class="task-text"') < page.text.index('class="task-answers"')
    assert "/media/portrait.png" in page.text


async def test_multi_choice_with_note_and_without_portrait_uses_two_columns(
    client, conn, seeded_c1
):
    teams = seeded_c1["teams"]
    attempt = attempt_for(conn, seeded_c1["run"].id, seeded_c1["contest"].id, teams[0].id)
    update_task(
        conn,
        attempt["task_id"],
        payload={"note": "Примечание", "statements": [{"id": "a", "text": "Утверждение"}]},
        answer={"correct": ["a"]},
    )
    page = await client.get(f"/team/{teams[0].id}")
    assert 'class="task-layout task-layout-text"' in page.text
    assert "task-layout-photo" not in page.text
    assert page.text.index('class="task-text"') < page.text.index('class="task-answers"')


async def test_multi_choice_with_portrait_and_without_note_keeps_photo_column(
    client, conn, seeded_c1
):
    teams = seeded_c1["teams"]
    attempt = attempt_for(conn, seeded_c1["run"].id, seeded_c1["contest"].id, teams[0].id)
    update_task(
        conn,
        attempt["task_id"],
        payload={"portrait": "/media/portrait.png", "statements": [{"id": "a", "text": "Утверждение"}]},
        answer={"correct": ["a"]},
    )
    page = await client.get(f"/team/{teams[0].id}")
    assert 'class="task-layout task-layout-photo"' in page.text
    assert "task-layout-text" not in page.text
    assert page.text.index('class="task-photo"') < page.text.index('class="task-answers"')


def test_task_layout_css_is_equal_height_grid():
    css = (Path(__file__).resolve().parents[1] / "app/static/app.css").read_text()
    layout = css.split(".task-layout {", 1)[1].split("}", 1)[0]
    text = css.split(".task-layout-text {", 1)[1].split("}", 1)[0]
    photo = css.split(".task-layout-photo {", 1)[1].split("}", 1)[0]
    both = css.split(".task-layout-photo.task-layout-text {", 1)[1].split("}", 1)[0]
    note = css.split(".task-text .note {", 1)[1].split("}", 1)[0]
    narrow = css.split("@media (max-width: 60rem) {", 1)[1].split("\n}", 1)[0]
    assert "display: grid;" in layout
    assert "align-items: stretch;" in layout
    assert "minmax(0, 1.1fr) minmax(0, 1fr)" in text
    assert "minmax(10rem, 18rem) minmax(0, 1fr)" in photo
    assert both.count("minmax(") == 3
    assert "grid-template-columns: minmax(0, 1fr);" in narrow
    assert "max-height: 14rem;" in narrow
    assert "max-height" not in note
    assert "overflow" not in note


async def test_answers_use_three_column_layout(client, conn, seeded_c1):
    teams = seeded_c1["teams"]
    run = seeded_c1["run"]
    contest = seeded_c1["contest"]
    attempt = attempt_for(conn, run.id, contest.id, teams[0].id)
    update_task(
        conn,
        attempt["task_id"],
        payload={
            "note": "Примечание к заданию",
            "portrait": "/media/portrait.png",
            "statements": [{"id": "a", "text": "Утверждение"}],
        },
        answer={"correct": ["a"]},
    )
    await _finish_all(client, conn, run, contest, teams)
    page = await client.get(f"/team/{teams[0].id}")
    assert 'class="task-layout task-layout-photo task-layout-text"' in page.text
    assert 'class="task-hero"' not in page.text
    assert page.text.index('class="task-photo"') < page.text.index('class="task-text"')
    assert page.text.index('class="task-text"') < page.text.index('class="statements"')
    assert "/media/portrait.png" in page.text


def test_hero_layout_removed_from_css():
    css = (Path(__file__).resolve().parents[1] / "app/static/app.css").read_text()
    assert ".task-hero" not in css


async def test_single_choice_task_uses_single_column(client, conn, seeded_c3):
    teams = seeded_c3["teams"]
    contest = seeded_c3["contest"]
    task = list_tasks(conn, contest.id)[0]
    update_task(
        conn,
        task.id,
        payload={
            "prompt": "Пятый лишний?",
            "items": [{"id": "i1", "text": "Алкалоз"}, {"id": "i3", "text": "Ацидоз"}],
        },
        answer={"correct": "i3"},
    )
    page = await client.get(f"/team/{teams[0].id}")
    assert "task-layout" not in page.text
    assert page.text.index("Пятый лишний?") < page.text.index('class="options"')


async def test_single_choice_task_without_prompt_shows_options(client, conn, seeded_c3):
    teams = seeded_c3["teams"]
    task = list_tasks(conn, seeded_c3["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"items": [{"id": "i1", "text": "Алкалоз"}, {"id": "i3", "text": "Ацидоз"}]},
        answer={"correct": "i3"},
    )
    page = await client.get(f"/team/{teams[0].id}")
    assert "task-layout" not in page.text
    assert 'class="options"' in page.text


async def test_single_choice_answers_put_explanation_under_options(client, conn, seeded_c3):
    teams = seeded_c3["teams"]
    contest = seeded_c3["contest"]
    task = list_tasks(conn, contest.id)[0]
    update_task(
        conn,
        task.id,
        payload={
            "prompt": "Пятый лишний?",
            "items": [{"id": "i1", "text": "Алкалоз"}, {"id": "i3", "text": "Ацидоз"}],
        },
        answer={
            "correct": "i3",
            "explanation": "Ацидоз — единственный вариант с повышенной кислотностью.",
        },
    )
    for team in teams:
        await client.post(f"/team/{team.id}/answer", json={"selected": "i3"})
        await client.post(f"/team/{team.id}/finish")
    page = await client.get(f"/team/{teams[0].id}")
    assert "task-layout" not in page.text
    assert page.text.rindex('class="option') < page.text.index('class="answer-explanation"')


async def test_team_sees_reference_after_contest(client, conn, seeded_c2):
    teams = seeded_c2["teams"]
    for team in teams:
        await client.post(f"/team/{team.id}/finish")
    page = await client.get(f"/team/{teams[0].id}")
    assert "кетоацидоз" in page.text
    assert 'class="done answer-reference"' in page.text
    assert "Конкурс завершён" not in page.text


async def test_team_sees_prompt_with_correct_option(client, conn, seeded_c3):
    teams = seeded_c3["teams"]
    contest = seeded_c3["contest"]
    task = list_tasks(conn, contest.id)[0]
    update_task(
        conn,
        task.id,
        payload={
            "prompt": "Пятый лишний?",
            "items": [{"id": "i1", "text": "Алкалоз"}, {"id": "i3", "text": "Ацидоз"}],
        },
        answer={"correct": "i3"},
    )
    for team in teams:
        await client.post(f"/team/{team.id}/answer", json={"selected": "i3"})
        await client.post(f"/team/{team.id}/finish")
    page = await client.get(f"/team/{teams[0].id}")
    assert "Пятый лишний?" in page.text
    assert "Ацидоз" in page.text
    assert "Конкурс завершён" not in page.text


async def test_team_sees_explanation_with_correct_option(client, conn, seeded_c3):
    teams = seeded_c3["teams"]
    contest = seeded_c3["contest"]
    task = list_tasks(conn, contest.id)[0]
    update_task(
        conn,
        task.id,
        payload={
            "prompt": "Пятый лишний?",
            "items": [{"id": "i1", "text": "Алкалоз"}, {"id": "i3", "text": "Ацидоз"}],
        },
        answer={
            "correct": "i3",
            "explanation": "Ацидоз — единственный вариант с повышенной кислотностью.",
        },
    )
    for team in teams:
        await client.post(f"/team/{team.id}/answer", json={"selected": "i3"})
        await client.post(f"/team/{team.id}/finish")
    page = await client.get(f"/team/{teams[0].id}")
    assert "Ацидоз — единственный вариант с повышенной кислотностью." in page.text


async def test_multi_choice_answers_show_explanation(client, conn, seeded_c1):
    teams = seeded_c1["teams"]
    run = seeded_c1["run"]
    contest = seeded_c1["contest"]
    attempt = attempt_for(conn, run.id, contest.id, teams[0].id)
    update_task(
        conn,
        attempt["task_id"],
        payload={"statements": [{"id": "a", "text": "Утверждение"}]},
        answer={"correct": ["a"], "explanation": "Пояснение к утверждению"},
    )
    task_page = await client.get(f"/team/{teams[0].id}")
    assert "Пояснение к утверждению" not in task_page.text
    await _finish_all(client, conn, run, contest, teams)
    page = await client.get(f"/team/{teams[0].id}")
    assert "Пояснение к утверждению" in page.text
    assert page.text.index("Утверждение") < page.text.index("Пояснение к утверждению")


async def test_free_text_answers_show_explanation(client, conn, seeded_c2):
    teams = seeded_c2["teams"]
    contest = seeded_c2["contest"]
    task = list_tasks(conn, contest.id)[0]
    update_task(
        conn,
        task.id,
        payload={"prompt": "Где логика?", "images": []},
        answer={"reference": "кетоацидоз", "explanation": "Пояснение к эталону"},
    )
    for team in teams:
        await client.post(f"/team/{team.id}/finish")
    page = await client.get(f"/team/{teams[0].id}")
    assert "Правильный ответ: кетоацидоз" in page.text
    assert "Пояснение к эталону" in page.text
    assert page.text.index("Правильный ответ: кетоацидоз") < page.text.index("Пояснение к эталону")


async def test_answers_replaced_when_next_contest_starts(master_client, client, seeded_event):
    teams = seeded_event["teams"]
    first = seeded_event["c1"]
    second = seeded_event["c2"]
    await master_client.post(f"/master/contest/{first.id}/open", follow_redirects=False)
    for team in teams:
        await client.post(f"/team/{team.id}/answer", json={"selected": ["a"]})
        await client.post(f"/team/{team.id}/finish")
    answers = await client.get(f"/team/{teams[0].id}")
    assert 'data-role="answers"' in answers.text
    await master_client.post(f"/master/contest/{second.id}/open", follow_redirects=False)
    next_task = await client.get(f"/team/{teams[0].id}")
    assert "Что это?" in next_task.text
    assert 'data-role="answers"' not in next_task.text


async def test_multi_choice_description_shown_in_answers(client, conn, seeded_c1):
    teams = seeded_c1["teams"]
    run = seeded_c1["run"]
    contest = seeded_c1["contest"]
    attempt = attempt_for(conn, run.id, contest.id, teams[0].id)
    update_task(
        conn,
        attempt["task_id"],
        payload={
            "statements": [{"id": "a", "text": "Утверждение"}],
            "description": "Правила конкурса в ответах",
        },
        answer={"correct": ["a"]},
    )
    await _finish_all(client, conn, run, contest, teams)
    page = await client.get(f"/team/{teams[0].id}")
    assert "Правила конкурса в ответах" in page.text
