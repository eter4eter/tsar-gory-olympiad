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
