import time
from pathlib import Path
from types import SimpleNamespace

from app.store.content import create_task, get_contest, get_task, list_tasks, update_task
from app.store.play import load_run, set_computed
from app.web.routes_team import team_events
from app.web.views import snapshot, totals


async def test_full_question_cycle(client, master_client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    run = seeded_quiz["run"]
    contest = seeded_quiz["contest"]
    _, question_30 = list_tasks(conn, contest.id)
    r = await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question_30.id})
    assert r.status_code == 200
    board = snapshot(conn, load_run(conn, run.id), "screen")["board"]
    assert board["current"]["text"].startswith("Вопрос")
    await master_client.post(
        "/master/quiz/judge", data={"team_id": teams[0].id, "correct": "0"}, follow_redirects=False
    )
    await client.post(f"/team/{teams[1].id}/buzz")
    await client.post(f"/team/{teams[2].id}/buzz")
    assert snapshot(conn, load_run(conn, run.id), "master")["board"]["quiz"]["buzz"] == teams[1].id
    await master_client.post(
        "/master/quiz/judge", data={"team_id": teams[1].id, "correct": "1"}, follow_redirects=False
    )
    totals_now = totals(conn, load_run(conn, run.id))
    assert totals_now[teams[1].id] == 30
    assert totals_now[teams[0].id] == -30


async def test_buzz_outside_steal_ignored(client, seeded_quiz):
    r = await client.post(f"/team/{seeded_quiz['teams'][1].id}/buzz")
    assert r.status_code == 409


def test_quiz_cell_centers_text():
    css = (Path(__file__).resolve().parents[1] / "app/static/quiz.css").read_text()
    rule = css.split(".quiz-cell {", 1)[1].split("}", 1)[0]
    assert "text-align: center;" in rule


async def test_team_quiz_board_has_side_categories(client, seeded_quiz):
    page = await client.get(f"/team/{seeded_quiz['teams'][0].id}")
    assert 'class="quiz-row"' in page.text
    row = page.text.split('class="quiz-row"', 1)[1]
    assert row.index('class="quiz-category"') < row.index('class="quiz-cell"')


def test_quiz_categories_are_horizontal_frames():
    css = (Path(__file__).resolve().parents[1] / "app/static/quiz.css").read_text()
    row = css.split(".quiz-row {", 1)[1].split("}", 1)[0]
    category = css.split(".quiz-category {", 1)[1].split("}", 1)[0]
    assert "var(--quiz-category-width) repeat(5, minmax(0, 1fr))" in row
    assert 'url("/static/img/quiz/frame_titlebar.svg")' in category
    assert "writing-mode: vertical-rl" not in category
    assert "rotate(180deg)" not in category
    assert "overflow: hidden;" in category


async def test_team_quiz_board_keeps_category_order(client, conn, seeded_quiz):
    contest = seeded_quiz["contest"]
    create_task(
        conn,
        contest.id,
        3,
        payload={"category": "Я", "value": 40, "question": "Вопрос 40", "answer_text": "Ответ"},
        answer={},
    )
    page = await client.get(f"/team/{seeded_quiz['teams'][0].id}")
    rows = page.text.split('class="quiz-row"')[1:]
    assert ">А</div>" in rows[0]
    assert ">Я</div>" in rows[1]
    board = snapshot(conn, load_run(conn, seeded_quiz["run"].id), "screen")["board"]
    assert [category for category in dict.fromkeys(t["category"] for t in board["tasks"])] == [
        "А",
        "Я",
    ]


async def test_team_quiz_board_keeps_single_question_category_in_one_row(
    client, conn, seeded_quiz
):
    contest = seeded_quiz["contest"]
    create_task(
        conn,
        contest.id,
        3,
        payload={"category": "Б", "value": 40, "question": "Вопрос 40", "answer_text": "Ответ"},
        answer={},
    )
    page = await client.get(f"/team/{seeded_quiz['teams'][0].id}")
    rows = page.text.split('class="quiz-row"')[1:]
    assert len(rows) == 2
    assert ">Б</div>" in rows[1]
    assert rows[1].count('class="quiz-cell"') == 1
    assert "40" in rows[1]


QUIZ_IMAGES = {
    "01_galaxy_purple.svg",
    "02_asteroid.svg",
    "03_ringed_planet_orange.svg",
    "04_purple_nebula.svg",
    "05_blue_moon.svg",
    "06_cratered_moon.svg",
    "07_earth.svg",
    "08_small_moon.svg",
    "09_lava_planet.svg",
    "10_saturn_middle.svg",
    "11_comet.svg",
    "12_blue_dome.svg",
    "13_asteroid_2.svg",
    "14_rocket.svg",
    "15_ring_portal.svg",
    "16_galaxy_2.svg",
    "17_constellation_1.svg",
    "18_star.svg",
    "19_nebula_2.svg",
    "20_constellation_2.svg",
    "21_blue_planet.svg",
    "22_ringed_planet_purple.svg",
    "23_blue_planet_2.svg",
    "24_asteroid_3.svg",
    "25_galaxy_3.svg",
}


async def test_quiz_board_cells_show_images_and_values(client, seeded_quiz):
    page = await client.get(f"/team/{seeded_quiz['teams'][0].id}")
    assert 'class="quiz-cell-image"' in page.text
    assert 'src="/static/img/quiz/' in page.text
    assert 'class="quiz-cell-value"' in page.text
    assert ">30</span>" in page.text


def test_quiz_image_mapping_is_stable_and_from_asset_set():
    from app.domain.quiz import quiz_image

    assert quiz_image("task-1") == quiz_image("task-1")
    assert quiz_image("task-1") in QUIZ_IMAGES
    assert len({quiz_image(f"task-{i}") for i in range(50)}) > 1


async def test_quiz_images_are_served(client):
    for name in QUIZ_IMAGES:
        response = await client.get(f"/static/img/quiz/{name}")
        assert response.status_code == 200, name
        assert len(response.content) > 100


def test_quiz_board_categories_are_framed_and_values_overlay_images():
    css = (Path(__file__).resolve().parents[1] / "app/static/quiz.css").read_text()
    category = css.split(".quiz-category {", 1)[1].split("}", 1)[0]
    assert 'url("/static/img/quiz/frame_titlebar.svg")' in category
    assert "border: none;" in category
    value = css.split(".quiz-cell-value {", 1)[1].split("}", 1)[0]
    assert "position: absolute;" in value
    assert "right:" in value
    assert "bottom:" in value
    assert "font-size: clamp(1.05rem, 2.6vh, 2.1rem);" in value


def test_team_and_screen_share_same_quiz_board_and_background():
    root = Path(__file__).resolve().parents[1]
    for base in ("app/templates/team/base.html", "app/templates/screen/base.html"):
        assert '/static/quiz.css' in (root / base).read_text(encoding="utf-8")
    css = (root / "app/static/quiz.css").read_text(encoding="utf-8")
    assert 'url("/static/img/quiz/stojak_back.svg")' in css
    assert "writing-mode: vertical-rl" not in css
    assert "overflow-x: auto" not in css
    assert (root / "app/static/img/quiz/stojak_back.svg").stat().st_size > 100
    assert (root / "app/static/img/quiz/frame_titlebar.svg").stat().st_size > 100


async def test_quiz_board_assets_are_served(client):
    for name in ("stojak_back.svg", "frame_titlebar.svg"):
        response = await client.get(f"/static/img/quiz/{name}")
        assert response.status_code == 200, name
        assert len(response.content) > 100


def test_screen_quiz_cells_render_images_and_values():
    js = (Path(__file__).resolve().parents[1] / "app/static/screen.js").read_text()
    grid = js.split("function renderQuizGrid(", 1)[1].split("function renderQuiz(", 1)[0]
    assert "task.image" in grid
    assert "quiz-cell-image" in grid
    assert "quiz-cell-value" in grid
    assert "task.value" in grid
    assert "setProperty('--quiz-rows'" in grid


def test_screen_quiz_grid_groups_same_category_like_team():
    js = (Path(__file__).resolve().parents[1] / "app/static/screen.js").read_text()
    grid = js.split("function renderQuizGrid(", 1)[1].split("function renderQuiz(", 1)[0]
    assert "task.category !== category" not in grid
    assert "new Map()" in grid
    assert "rowsByCategory.get(task.category)" in grid
    assert "setProperty('--quiz-rows', String(rows.length || 1))" in grid


def test_quiz_cells_are_unframed_and_rows_fit_screen():
    css = (Path(__file__).resolve().parents[1] / "app/static/quiz.css").read_text()
    board = css.split(".quiz-board {", 1)[1].split("}", 1)[0]
    cell = css.split(".quiz-cell {", 1)[1].split("}", 1)[0]
    image = css.split(".quiz-cell-image {", 1)[1].split("}", 1)[0]
    row = css.split(".quiz-row {", 1)[1].split("}", 1)[0]
    assert "flex: 1 1 0;" in board
    assert "min-height: 0;" in board
    assert "background: transparent;" in cell
    assert "border: none;" in cell
    assert "box-shadow: none;" in cell
    assert "object-fit: contain;" in image
    assert "flex: 1 1" in row
    assert "--quiz-rows" in row
    assert "min-height: 0;" in row


async def test_team_quiz_page_has_shared_board_markup(client, seeded_quiz):
    page = await client.get(f"/team/{seeded_quiz['teams'][0].id}")
    assert 'class="quiz-board"' in page.text
    assert 'class="quiz-grid"' not in page.text
    screen = await client.get("/screen")
    assert 'class="quiz-board"' in screen.text


async def test_team_quiz_grid_sets_row_count(client, seeded_quiz):
    page = await client.get(f"/team/{seeded_quiz['teams'][0].id}")
    assert 'style="--quiz-rows: 1"' in page.text


async def test_screen_board_tasks_include_quiz_image(conn, seeded_quiz):
    board = snapshot(conn, load_run(conn, seeded_quiz["run"].id), "screen")["board"]
    assert board["tasks"]
    for task in board["tasks"]:
        assert task["image"] in QUIZ_IMAGES


async def test_team_hides_quiz_grid_while_question_open(
    client, master_client, conn, seeded_quiz
):
    teams = seeded_quiz["teams"]
    _, question_30 = list_tasks(conn, seeded_quiz["contest"].id)
    await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question_30.id})

    for team in teams[:2]:
        page = await client.get(f"/team/{team.id}")
        assert 'class="quiz-question"' in page.text
        assert 'class="quiz-board"' not in page.text

    await master_client.post(
        "/master/quiz/judge",
        data={"team_id": teams[0].id, "correct": "0"},
        follow_redirects=False,
    )
    steal = await client.get(f"/team/{teams[1].id}")
    assert 'id="buzz"' in steal.text
    assert 'class="quiz-board"' not in steal.text

    await client.post(f"/team/{teams[1].id}/buzz")
    answer = await client.get(f"/team/{teams[1].id}")
    assert 'class="quiz-question"' in answer.text
    assert 'class="quiz-board"' not in answer.text

    await master_client.post(
        "/master/quiz/judge",
        data={"team_id": teams[1].id, "correct": "1"},
        follow_redirects=False,
    )
    board = await client.get(f"/team/{teams[1].id}")
    assert 'class="quiz-board"' in board.text


async def test_steal_flash_only_for_buzzing_team(client, master_client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    _, question_30 = list_tasks(conn, seeded_quiz["contest"].id)
    await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question_30.id})
    chooser = await client.get(f"/team/{teams[0].id}")
    assert 'data-flash="steal"' not in chooser.text
    await master_client.post(
        "/master/quiz/judge", data={"team_id": teams[0].id, "correct": "0"}, follow_redirects=False
    )
    await client.post(f"/team/{teams[1].id}/buzz")
    buzzed = await client.get(f"/team/{teams[1].id}")
    assert 'data-flash="steal"' in buzzed.text
    other = await client.get(f"/team/{teams[2].id}")
    assert 'data-flash="steal"' not in other.text


def test_quiz_steal_flash_is_fullscreen_acid_green():
    css = (Path(__file__).resolve().parents[1] / "app/static/app.css").read_text()
    flash = css.split('.quiz[data-flash="steal"]::before {', 1)[1].split("}", 1)[0]
    assert "position: fixed;" in flash
    assert "inset: 0;" in flash
    assert "pointer-events: none;" in flash
    keyframes = css.split("@keyframes quiz-steal-flash {", 1)[1].split("}", 1)[0]
    assert "#39ff14" in keyframes
    assert "opacity: 1;" in keyframes


async def test_team_page_carries_run_version(client, conn, seeded_quiz):
    run = load_run(conn, seeded_quiz["run"].id)
    team = seeded_quiz["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert f'data-version="{run.updated_at}"' in page.text
    assert snapshot(conn, run, "team", team_id=team.id)["version"] == str(run.updated_at)


async def test_team_events_starts_with_current_version(conn, seeded_quiz):
    run = load_run(conn, seeded_quiz["run"].id)
    team = seeded_quiz["teams"][0]

    class HubStub:
        initial = None

        def stream(self, role, initial=None):
            self.initial = initial

            async def iterator():
                yield ": ping\n\n"

            return iterator()

    hub = HubStub()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(hub=hub)))
    response = await team_events(request, team.id, conn)
    assert hub.initial == {"version": str(run.updated_at)}
    await response.body_iterator.aclose()


async def test_screen_snapshot_hides_quiz_answer(client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    run = seeded_quiz["run"]
    question = list_tasks(conn, seeded_quiz["contest"].id)[1]
    await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question.id})
    current = load_run(conn, run.id)
    screen = snapshot(conn, current, "screen")
    assert screen["board"]["current"]["text"].startswith("Вопрос")
    assert screen["board"]["current"]["answer"] is None
    master = snapshot(conn, current, "master")
    assert master["board"]["current"]["answer"]
    team = snapshot(conn, current, "team", team_id=teams[0].id)
    assert "answer_text" not in (team["my"]["task"]["payload"] or {})


async def test_quiz_pages_render(client, master_client, seeded_quiz):
    teams = seeded_quiz["teams"]
    contest = seeded_quiz["contest"]
    page = await client.get(f"/team/{teams[0].id}")
    assert page.status_code == 200
    assert "Выбирайте вопрос" in page.text
    master = await master_client.get(f"/master/contest/{contest.id}/review")
    assert master.status_code == 200
    screen = await client.get("/screen")
    assert screen.status_code == 200
    assert 'data-role="quiz"' in screen.text


async def test_manual_partial_points(client, master_client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    run = seeded_quiz["run"]
    contest = seeded_quiz["contest"]
    _, question_30 = list_tasks(conn, contest.id)
    await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question_30.id})
    response = await master_client.post(
        "/master/quiz/judge",
        data={"team_id": teams[0].id, "correct": "partial", "manual": "12"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert totals(conn, load_run(conn, run.id))[teams[0].id] == 12
    board = snapshot(conn, load_run(conn, run.id), "screen")["board"]
    assert board["quiz"]["phase"] == "select"
    assert board["quiz"]["questions"][question_30.id] == "closed"


async def test_manual_points_above_nominal_rejected(client, master_client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    _, question_30 = list_tasks(conn, seeded_quiz["contest"].id)
    await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question_30.id})
    response = await master_client.post(
        "/master/quiz/judge",
        data={"team_id": teams[0].id, "correct": "partial", "manual": "31"},
        follow_redirects=False,
    )
    assert response.status_code == 400


async def test_screen_marks_question_stage(client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    question = list_tasks(conn, seeded_quiz["contest"].id)[1]
    await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question.id})
    page = await client.get("/screen")
    assert 'data-quiz-stage="question"' in page.text
    assert 'data-quiz-media="no"' in page.text
    assert "А · 30" in page.text
    assert "Вопрос 30" in page.text


async def test_screen_marks_question_with_media(client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    _, question_30 = list_tasks(conn, seeded_quiz["contest"].id)
    task = get_task(conn, question_30.id)
    update_task(
        conn,
        task.id,
        payload={**task.payload, "media": ["/media/q.png"]},
        answer=task.answer,
    )
    await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question_30.id})
    page = await client.get("/screen")
    assert 'data-quiz-media="yes"' in page.text


def test_screen_board_rows_use_shared_categories():
    css = (Path(__file__).resolve().parents[1] / "app/static/quiz.css").read_text()
    row = css.split(".quiz-row {", 1)[1].split("}", 1)[0]
    category = css.split(".quiz-category {", 1)[1].split("}", 1)[0]
    assert "var(--quiz-category-width) repeat(5, minmax(0, 1fr))" in row
    assert 'url("/static/img/quiz/frame_titlebar.svg")' in category
    assert "writing-mode: vertical-rl" not in category


def test_screen_skips_question_grid_when_task_open():
    js = (Path(__file__).resolve().parents[1] / "app/static/screen.js").read_text()
    body = js.split("function renderQuiz(", 1)[1].split("function renderVideo(", 1)[0]
    assert "if (!board.current) renderQuizGrid(tasks);" in body


def test_screen_enlarges_question_media():
    css = (Path(__file__).resolve().parents[1] / "app/static/screen.css").read_text()
    container = css.split(
        '[data-scene="quiz"][data-quiz-stage="question"] .question-media {', 1
    )[1].split("}", 1)[0]
    assert "flex: 1 1 0;" in container
    assert "min-height: 0;" in container
    media = css.split('[data-scene="quiz"][data-quiz-stage="question"] .question-media img,', 1)[1]
    media = media.split("}", 1)[0]
    assert "max-height: 100%;" in media
    assert "max-width: 100%;" in media
    assert "object-fit: contain;" in media
    shrink = css.split("[data-quiz-media=\"yes\"] .quiz-question-screen", 1)[1]
    assert "font-size: 2.4rem;" in shrink.split("}", 1)[0]
    assert (
        '[data-scene="quiz"][data-quiz-stage="question"][data-quiz-media="yes"]'
        in css
    )


def test_screen_quiz_header_clears_frame():
    root = Path(__file__).resolve().parents[1]
    quiz_css = (root / "app/static/quiz.css").read_text(encoding="utf-8")
    board = quiz_css.split(
        'body[data-scene="quiz"][data-quiz-stage="board"] .stage {', 1
    )[1].split("}", 1)[0]
    assert "padding: clamp(4rem, 9vh, 5.5rem)" in board
    screen_css = (root / "app/static/screen.css").read_text(encoding="utf-8")
    question = screen_css.split(
        '[data-scene="quiz"][data-quiz-stage="question"] .stage {', 1
    )[1].split("}", 1)[0]
    assert "padding: clamp(4rem, 9vh, 5.5rem)" in question


async def test_screen_returns_to_board_after_answer(client, master_client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    question = list_tasks(conn, seeded_quiz["contest"].id)[1]
    await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question.id})
    await master_client.post(
        "/master/quiz/judge",
        data={"team_id": teams[0].id, "correct": "1"},
        follow_redirects=False,
    )
    page = await client.get("/screen")
    assert 'data-quiz-stage="board"' in page.text
    assert "Вопрос 30" not in page.text


async def test_screen_hides_quiz_question_on_results(client, master_client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    question = list_tasks(conn, seeded_quiz["contest"].id)[1]
    await client.post(f"/team/{teams[0].id}/quiz/select", json={"task_id": question.id})
    await master_client.post("/master/scene", data={"phase": "results"}, follow_redirects=False)
    page = await client.get("/screen")
    assert 'data-quiz-stage="board"' in page.text
    assert "Вопрос 30" not in page.text


async def test_master_edits_question_from_quiz_panel(master_client, conn, seeded_quiz):
    contest = seeded_quiz["contest"]
    task = list_tasks(conn, contest.id)[0]
    page = await master_client.get(f"/master/contest/{contest.id}/review")
    assert f"/master/tasks/{task.id}" in page.text
    response = await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "next": f"/master/contest/{contest.id}/review",
            "category": "НОВАЯ",
            "value": "25",
            "question": "Новый вопрос?",
            "answer_text": "Новый ответ",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == f"/master/contest/{contest.id}/review"
    saved = get_task(conn, task.id)
    assert saved.payload["category"] == "НОВАЯ"
    assert saved.payload["value"] == 25
    assert saved.payload["question"] == "Новый вопрос?"
    assert saved.payload["answer_text"] == "Новый ответ"


async def test_quiz_close_uses_configured_places(master_client, conn, seeded_quiz):
    contest = seeded_quiz["contest"]
    run = seeded_quiz["run"]
    teams = seeded_quiz["teams"]
    data = {
        "title": contest.title,
        "work_seconds": str(contest.work_seconds or 0),
        "round_no": str(contest.round_no),
        "order_no": str(contest.order_no),
    }
    data |= {
        f"place-{index}": str(value) for index, value in enumerate([50, 40, 30, 20, 10, 5, 3, 1])
    }
    saved = await master_client.post(
        f"/master/contests/{contest.id}", data=data, follow_redirects=False
    )
    assert saved.status_code == 303
    assert get_contest(conn, contest.id).rubric["places"] == [50, 40, 30, 20, 10, 5, 3, 1]
    set_computed(conn, run.id, contest.id, teams[0].id, 30, time.time())
    set_computed(conn, run.id, contest.id, teams[1].id, 10, time.time())
    await master_client.post(f"/master/contest/{contest.id}/close", follow_redirects=False)
    after = totals(conn, load_run(conn, run.id))
    assert after[teams[0].id] == 50
    assert after[teams[1].id] == 40


async def test_quiz_close_converts_to_places(master_client, conn, seeded_quiz_scored):
    teams = seeded_quiz_scored["teams"]
    run = seeded_quiz_scored["run"]
    contest = seeded_quiz_scored["contest"]
    await master_client.post(f"/master/contest/{contest.id}/close", follow_redirects=False)
    again = load_run(conn, run.id)
    assert totals(conn, again)[teams[0].id] == 8
    assert totals(conn, again)[teams[2].id] == 7
    assert totals(conn, again)[teams[1].id] == 0
