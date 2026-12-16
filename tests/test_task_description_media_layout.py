from pathlib import Path

from app.store.content import get_task, list_tasks
from app.store.play import load_run
from app.web.config_forms import build_task
from app.web.views import snapshot

ROOT = Path(__file__).resolve().parents[1]


class Form(dict):
    def getlist(self, key):
        value = self.get(key, [])
        return value if isinstance(value, list) else [value]


def _form(kind, description=None):
    data = {}
    if kind == "multi_choice3":
        data.update(
            statement_id=[""],
            statement_text=["Утверждение"],
            correct=["0"],
        )
    elif kind == "free_text":
        data.update(prompt="Задание", reference="Ответ", images="", hints="")
    elif kind == "single_choice":
        data.update(
            prompt="Задание",
            item_id=["i1"],
            item_text=["Вариант"],
            correct_index="0",
        )
    elif kind == "quiz_board":
        data.update(
            category="Категория",
            value="10",
            question="Вопрос",
            answer_text="Ответ",
            media="",
        )
    elif kind == "video_question":
        data.update(video="/media/v.mp4", question="Вопрос", reference="Ответ")
    if description is not None:
        data["description"] = description
    return Form(data)


def test_description_is_saved_for_every_contest_kind():
    for kind in (
        "multi_choice3",
        "free_text",
        "single_choice",
        "quiz_board",
        "video_question",
    ):
        payload, _ = build_task(kind, _form(kind, "Правила задания"))
        assert payload["description"] == "Правила задания", kind


def test_description_is_kept_when_absent_and_removed_when_empty():
    for kind in (
        "multi_choice3",
        "free_text",
        "single_choice",
        "quiz_board",
        "video_question",
    ):
        existing = {"description": "Сохранённое описание"}
        kept, _ = build_task(kind, _form(kind), existing, {})
        assert kept["description"] == "Сохранённое описание", kind
        removed, _ = build_task(kind, _form(kind, ""), existing, {})
        assert "description" not in removed, kind


async def test_tasks_page_has_description_field_for_all_kinds(master_client, seeded_full):
    for contest in seeded_full["contests"]:
        page = await master_client.get(f"/master/contests/{contest.id}/tasks")
        assert page.status_code == 200, contest.kind
        assert 'name="description"' in page.text, contest.kind
        assert "Описание задания" in page.text, contest.kind


async def test_free_text_description_shown_on_task_and_answers_pages(
    client, master_client, conn, seeded_c2
):
    task = list_tasks(conn, seeded_c2["contest"].id)[0]
    description = "Правила конкурса «Где логика?»"
    response = await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "prompt": "Что это?",
            "images": "",
            "hints": "",
            "reference": "кетоацидоз",
            "description": description,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert get_task(conn, task.id).payload["description"] == description
    team = seeded_c2["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert 'class="task-head"' in page.text
    assert description in page.text
    for item in seeded_c2["teams"]:
        await client.post(f"/team/{item.id}/finish")
    answers = await client.get(f"/team/{team.id}")
    assert description in answers.text


async def test_quiz_question_description_reaches_team_and_screen(
    client, master_client, conn, seeded_quiz
):
    task = list_tasks(conn, seeded_quiz["contest"].id)[1]
    description = "Правила вопроса «Свояка»"
    response = await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "category": "А",
            "value": "30",
            "question": "Вопрос 30",
            "answer_text": "Ответ",
            "media": "",
            "description": description,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    team = seeded_quiz["teams"][0]
    await client.post(f"/team/{team.id}/quiz/select", json={"task_id": task.id})
    team_page = await client.get(f"/team/{team.id}")
    assert 'class="task-head"' in team_page.text
    assert description in team_page.text
    screen_page = await client.get("/screen")
    assert description in screen_page.text
    state = snapshot(conn, load_run(conn, seeded_quiz["run"].id), "screen")
    assert state["contest"]["description"] == description


async def test_screen_header_shows_title_description_left_and_timer_right(client, seeded_c1):
    page = await client.get("/screen")
    assert 'class="scene-head"' in page.text
    assert 'data-role="description"' in page.text
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    head = css.split(".scene-head {", 1)[1].split("}", 1)[0]
    assert "justify-content: space-between;" in head
    assert "text-align: left;" in head
    title = css.split(".scene-title {", 1)[1].split("}", 1)[0]
    assert "text-align: left;" in title
    timer = css.split('[data-phase="work"][data-main-scene="contest"] .timer {', 1)[1]
    timer = timer.split("}", 1)[0]
    assert "right:" in timer
    assert "left: 50%;" not in timer
    assert "translateX(-50%)" not in timer
    js = (ROOT / "app/static/screen.js").read_text(encoding="utf-8")
    assert "data-role=\"description\"" in js
    assert "state.contest.description" in js


def test_team_header_places_title_description_left_and_timer_right():
    css = (ROOT / "app/static/app.css").read_text(encoding="utf-8")
    head = css.split(".task-head {", 1)[1].split("}", 1)[0]
    assert "justify-content: space-between;" in head
    assert "text-align: left;" in head
    title = css.split(".contest-title {", 1)[1].split("}", 1)[0]
    assert "text-align: left;" in title
    timer = css.split(".task-head .timer {", 1)[1].split("}", 1)[0]
    assert "margin-left: auto;" in timer
    assert "text-align: right;" in timer


def test_team_quiz_question_media_fills_screen():
    css = (ROOT / "app/static/quiz.css").read_text(encoding="utf-8")
    question = css.split("body.team.quiz-page .quiz-question {", 1)[1].split("}", 1)[0]
    assert "flex: 1 1 0;" in question
    assert "min-height: 0;" in question
    media = css.split(
        "body.team.quiz-page .quiz-question .question-media {", 1
    )[1].split("}", 1)[0]
    assert "flex: 1 1 0;" in media
    assert "min-height: 0;" in media
    item = css.split(
        "body.team.quiz-page .quiz-question .question-media img,", 1
    )[1].split("}", 1)[0]
    assert "max-height: 100%;" in item
    assert "max-width: 100%;" in item
    assert "object-fit: contain;" in item
