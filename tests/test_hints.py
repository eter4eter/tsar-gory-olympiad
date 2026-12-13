from app.store.content import list_tasks, update_task
from app.store.play import attempt_for, find_run
from app.web.views import snapshot


def _open_hints(conn, seeded_c2):
    contest = seeded_c2["contest"]
    task = list_tasks(conn, contest.id)[0]
    update_task(
        conn,
        task.id,
        payload={
            "prompt": "Где логика?",
            "images": ["/media/1.png", "/media/2.png", "/media/3.png"],
            "hints": ["первая подсказка", "вторая подсказка", "третья подсказка"],
        },
        answer={"reference": "ответ"},
    )
    return seeded_c2["teams"], contest


async def _save_hint(client, conn, seeded_c2, team, index):
    return await client.post(f"/team/{team.id}/hint", json={"index": index})


async def test_team_sees_hint_button_under_each_image(client, conn, seeded_c2):
    teams, _ = _open_hints(conn, seeded_c2)
    page = await client.get(f"/team/{teams[0].id}")
    assert page.text.count("data-hint=") == 3
    assert page.text.index('src="/media/1.png"') < page.text.index('data-hint="0"')


async def test_taken_hint_text_replaces_button(client, conn, seeded_c2):
    teams, _ = _open_hints(conn, seeded_c2)
    assert (await _save_hint(client, conn, seeded_c2, teams[0], 0)).status_code == 200
    page = await client.get(f"/team/{teams[0].id}")
    assert "первая подсказка" in page.text
    assert page.text.count("data-hint=") == 2


async def test_hint_and_text_are_saved_together(client, conn, seeded_c2):
    teams, contest = _open_hints(conn, seeded_c2)
    team = teams[0]
    await client.post(f"/team/{team.id}/answer", json={"text": "черновик"})
    await _save_hint(client, conn, seeded_c2, team, 1)
    await client.post(f"/team/{team.id}/answer", json={"text": "новый текст"})
    saved = attempt_for(conn, seeded_c2["run"].id, contest.id, team.id)
    assert saved["answer"] == {"text": "новый текст", "hints": [1]}


async def test_hint_is_idempotent(client, conn, seeded_c2):
    teams, contest = _open_hints(conn, seeded_c2)
    team = teams[0]
    assert (await _save_hint(client, conn, seeded_c2, team, 1)).status_code == 200
    assert (await _save_hint(client, conn, seeded_c2, team, 1)).status_code == 200
    saved = attempt_for(conn, seeded_c2["run"].id, contest.id, team.id)
    assert saved["answer"] == {"hints": [1]}


async def test_hint_rejects_bad_index(client, conn, seeded_c2):
    teams, _ = _open_hints(conn, seeded_c2)
    for bad in (3, -1, "0", 1.5, True):
        response = await _save_hint(client, conn, seeded_c2, teams[0], bad)
        assert response.status_code == 400


async def test_hint_rejected_after_finish(client, conn, seeded_c2):
    teams, _ = _open_hints(conn, seeded_c2)
    await client.post(f"/team/{teams[0].id}/finish")
    assert (await _save_hint(client, conn, seeded_c2, teams[0], 0)).status_code == 409


async def test_hint_rejected_when_paused(master_client, client, conn, seeded_c2):
    teams, contest = _open_hints(conn, seeded_c2)
    await master_client.post(f"/master/contest/{contest.id}/pause", follow_redirects=False)
    assert (await _save_hint(client, conn, seeded_c2, teams[0], 0)).status_code == 409


async def test_hint_rejected_after_deadline(client, conn, seeded_c2_expired):
    team = seeded_c2_expired["teams"][0]
    attempt = attempt_for(
        conn,
        seeded_c2_expired["run"].id,
        seeded_c2_expired["contest"].id,
        team.id,
    )
    update_task(
        conn,
        attempt["task_id"],
        payload={"prompt": "?", "images": [], "hints": ["подсказка"]},
        answer={"reference": "ответ"},
    )
    response = await client.post(f"/team/{team.id}/hint", json={"index": 0})
    assert response.status_code == 409


async def test_team_snapshot_hides_hints(conn, seeded_c2):
    teams, _ = _open_hints(conn, seeded_c2)
    run = find_run(conn, seeded_c2["event"].id)
    payload = snapshot(conn, run, "team", teams[0].id)
    assert "hints" not in payload["my"]["task"]["payload"]


async def test_hint_penalty_reduces_unscored_total(client, conn, seeded_c2):
    teams, _ = _open_hints(conn, seeded_c2)
    team = teams[0]
    await _save_hint(client, conn, seeded_c2, team, 0)
    await _save_hint(client, conn, seeded_c2, team, 1)
    board = snapshot(conn, find_run(conn, seeded_c2["event"].id), "master")
    totals = {item["id"]: item["total"] for item in board["teams"]}
    assert totals[team.id] == -2


async def test_hint_penalty_applies_to_master_score(master_client, client, conn, seeded_c2):
    teams, contest = _open_hints(conn, seeded_c2)
    team = teams[0]
    await _save_hint(client, conn, seeded_c2, team, 0)
    await _save_hint(client, conn, seeded_c2, team, 1)
    await master_client.post(
        f"/master/score/{contest.id}/{team.id}",
        data={"value": "6", "reason": ""},
        follow_redirects=False,
    )
    board = snapshot(conn, find_run(conn, seeded_c2["event"].id), "master")
    totals = {item["id"]: item["total"] for item in board["teams"]}
    assert totals[team.id] == 4
    assert totals[teams[1].id] == 0
    page = await master_client.get(f"/master/contest/{contest.id}/review")
    assert "6 − 2" in page.text
    assert "первая подсказка" in page.text
    assert "вторая подсказка" in page.text


async def test_hint_penalty_in_csv(master_client, client, conn, seeded_c2):
    teams, _ = _open_hints(conn, seeded_c2)
    await _save_hint(client, conn, seeded_c2, teams[0], 0)
    response = await master_client.get("/master/results.csv")
    assert f"{teams[0].name},Где логика?,-1" in response.text


async def test_hints_without_images_are_shown_separately(client, conn, seeded_c2):
    teams, _ = _open_hints(conn, seeded_c2)
    task = list_tasks(conn, seeded_c2["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"prompt": "Где логика?", "images": [], "hints": ["первая", "вторая"]},
        answer={"reference": "ответ"},
    )
    page = await client.get(f"/team/{teams[0].id}")
    assert page.text.count("data-hint=") == 2
    assert 'class="task-hints"' in page.text


async def test_more_images_than_hints_renders_only_hint_buttons(client, conn, seeded_c2):
    teams, _ = _open_hints(conn, seeded_c2)
    task = list_tasks(conn, seeded_c2["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={
            "prompt": "Где логика?",
            "images": ["/media/1.png", "/media/2.png", "/media/3.png"],
            "hints": ["единственная"],
        },
        answer={"reference": "ответ"},
    )
    page = await client.get(f"/team/{teams[0].id}")
    assert page.text.count("data-hint=") == 1
    assert page.text.count('class="task-image"') == 3
