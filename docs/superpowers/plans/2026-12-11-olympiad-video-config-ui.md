# Один ролик, полный пульт и офлайн-Bootstrap — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Перевести конкурс 5 на один общий ролик, дать ведущему полный доступ к конфигурации из пульта и перевести пульт и ноутбуки команд на локальный светлый Bootstrap.

**Architecture:** Конкурс `video_question` хранит одно задание, назначенное всем командам; состояние партии держит `task_id`, окно ответов и флаг эталона. Конфигурация переносится из скриптов и сырого JSON в серверные Jinja-формы; новые маршруты живут в `app/web/routes_config.py`, разбор форм — в `app/web/config_forms.py`. Bootstrap 5.3.9 лежит в `app/static/vendor/` и отдаётся приложением; проектор не меняется.

**Tech Stack:** Python 3.12, FastAPI, Jinja2, sqlite3, pytest, Bootstrap 5.3.9 (только CSS).

**Spec:** `docs/superpowers/specs/2026-12-11-olympiad-video-config-ui-design.md`

## Global Constraints

- Новых Python-зависимостей нет: FastAPI, Jinja2, python-multipart, pytest, httpx, ruff.
- Bootstrap 5.3.9: только `bootstrap.min.css` и `LICENSE`, локально в `app/static/vendor/bootstrap/`; JS-bundle, CDN, `@import` и внешние шрифты запрещены.
- Светлая тема `data-bs-theme="light"` на пульте и у команд; `/screen` остаётся тёмным, его CSS не переписывается.
- Одна активная олимпиада; у видео-конкурса ровно одно задание; PIN и пути к базе/медиа остаются переменными окружения.
- Схема БД не меняется, миграций нет.
- Все маршруты `/master*` остаются под PIN; SSE-поток живёт на `/master/events`, страница олимпиады — на `/master/event`.
- Сырой JSON-редактор заданий убирается; конфигурация пишется только формами.
- Неизвестные ключи `rubric`, `payload` и `answer` при правке сохраняются.
- Загрузка медиа: изображения, видео и аудио, лимит 200 МБ.
- Тесты: `uv run pytest -q`; линт: `uv run ruff check .`.
- Работать в текущем дереве; worktree не создавать.
- Коммит задачи — только после паузы на просмотр диффа и команды пользователя; коммитить с `--no-gpg-sign`.

## Review Focus

- **Старая партия с `order`/`index` в видео-состоянии.** Снимок не должен падать; доска видео пустая, ведущий видит необходимость сброса. Тест — Task 1, `test_old_video_state_does_not_crash`.
- **Старое задание `single_choice` с `payload.options`.** Страница команды показывает варианты, сохранение переводит их в `items` без потери. Тест — Task 7, `test_single_choice_legacy_options_shown_and_converted`.
- **Правка контента не теряет неизвестные ключи.** `rubric`, `payload` и `answer` сливаются, а не заменяются. Тесты — Task 4, 5, 6.
- **Видео-конкурс с нулём или двумя заданиями.** Открытие отвечает 400, второе задание не создаётся. Тест — Task 1, `test_video_open_requires_exactly_one_task`.
- **Страницы не тянут внешние ресурсы.** Шаблоны и собственный CSS ссылаются только на локальные файлы. Тест — Task 2, `test_no_external_assets`.

---

### Task 1: Конкурс 5 — один общий ролик

**Files:**
- Modify: `app/store/play.py:70-113` (`open_contest`)
- Modify: `app/web/video_flow.py` (целиком)
- Modify: `app/web/views.py:41-70` (`_video_board`)
- Modify: `app/web/routes_master.py:114-133` (`open_route`), `:216-268` (`review`), `:358-370` (удалить `video_next`), `:600-611` (`tasks_create`)
- Modify: `app/templates/master/video.html`, `app/templates/screen/video.html`
- Modify: `app/static/screen.js:100-131`, `app/static/screen.css:125-165`
- Modify: `app/templates/team/video_answer.html`
- Modify: `scripts/seed_demo.py:75-88`
- Test: `tests/conftest.py:279-301`, `tests/test_video.py`, `tests/test_seed.py`

**Interfaces:**
- Consumes: `list_tasks(conn, contest_id) -> list[Task]`, `attempt_for(...)`, `get_task(conn, task_id)`.
- Produces: `run.state["video"] = {"task_id": str, "answers_deadline": float | None, "revealed": bool, "started_at": float}`.
- Produces: `start_video_for(conn, run, contest, now: float) -> None`, `load_video(run) -> dict`, `current_task(conn, video: dict) -> Task | None`, `open_answers(run, now: float) -> None`, `reveal(run) -> None`.
- Produces: `_video_board(conn, run, contest, role) -> dict | None`; `board["video"] = {"src", "question", "answers_deadline", "revealed", "reference"}`.

- [ ] **Step 1: Написать падающие тесты назначения и окна ответов**

```python
from app.store.content import list_tasks
from app.store.play import attempt_for, open_contest, start_run
from app.web.video_flow import open_answers


def test_video_assigns_the_same_task_to_all(conn, event, teams, contest_video):
    run = start_run(conn, event.id)
    run = open_contest(conn, run, contest_video, [t.id for t in teams], now=1000.0)
    task_id = list_tasks(conn, contest_video.id)[0].id
    assigned = {
        attempt_for(conn, run.id, contest_video.id, team.id)["task_id"]
        for team in teams
    }
    assert assigned == {task_id}
    assert run.state["work_deadline"] is None


def test_open_answers_sets_work_window_only(conn, seeded_video):
    run = seeded_video["run"]
    run.state["contest_deadline"] = 2000.0
    open_answers(run, 1000.0)
    assert run.state["video"]["answers_deadline"] == 1180.0
    assert run.state["work_deadline"] == 1180.0
    assert run.state["contest_deadline"] == 2000.0
```

- [ ] **Step 2: Прогнать — тесты падают**

Run: `uv run pytest tests/test_video.py -q`
Expected: FAIL: у команд разные задания, `work_deadline` не `None`, `open_answers` меняет `contest_deadline`.

- [ ] **Step 3: Реализовать назначение и состояние**

В `open_contest`: для `contest.kind == "video_question"` записывать `pool[0].id` каждой команде и ставить `work_deadline = None`; для остальных видов оставить круговую раздачу и текущий расчёт дедлайна. В `video_flow.py` заменить состояние на `task_id`; `start_video_for` берёт `list_tasks(conn, contest.id)[0]`; `load_video` возвращает новую форму; `current_task(conn, video)` читает `get_task(conn, video["task_id"])`; `open_answers` ставит только `answers_deadline` и `work_deadline`; `reveal(run)` ставит `revealed = True`.

- [ ] **Step 4: Прогнать — тесты назначения проходят**

Run: `uv run pytest tests/test_video.py -q`
Expected: назначение и окно PASS; остальные видео-тесты ещё падают на старой доске.

- [ ] **Step 5: Написать падающие тесты доски, совместимости и открытия**

```python
from app.store.content import create_contest, create_task
from app.web.video_flow import reveal
from app.web.views import snapshot


def test_video_board_shows_reference_only_after_reveal(conn, seeded_video):
    run, contest = seeded_video["run"], seeded_video["contest"]
    before = snapshot(conn, run, "screen")["board"]["video"]
    assert before["src"] == "/media/video1.mp4"
    assert before["reference"] is None
    reveal(run)
    after = snapshot(conn, run, "screen")["board"]["video"]
    assert after["revealed"] is True
    assert after["reference"] == "Ответ 1"
    team = seeded_video["teams"][0]
    team_board = snapshot(conn, run, "team", team_id=team.id)["board"]["video"]
    assert team_board["reference"] is None


def test_old_video_state_does_not_crash(conn, seeded_video):
    run = seeded_video["run"]
    run.state["video"] = {"order": [t.id for t in seeded_video["teams"]], "index": 0}
    assert snapshot(conn, run, "screen")["board"]["video"] is None


async def test_video_open_requires_exactly_one_task(master_client, conn, event):
    contest = create_contest(conn, event.id, 3, 1, "video_question", "Видео", 0, 0)
    response = await master_client.post(
        f"/master/contest/{contest.id}/open", follow_redirects=False
    )
    assert response.status_code == 400
    assert "одно задание" in response.text
    create_task(conn, contest.id, 1, {"video": "/media/a.mp4", "question": "?"}, {"reference": "!"})
    create_task(conn, contest.id, 2, {"video": "/media/b.mp4", "question": "?"}, {"reference": "!"})
    response = await master_client.post(
        f"/master/contest/{contest.id}/open", follow_redirects=False
    )
    assert response.status_code == 400
```

- [ ] **Step 6: Прогнать — новые тесты падают**

Run: `uv run pytest tests/test_video.py -q`
Expected: FAIL: доска читает `order`, старый ключ ломает снимок, открытие не проверяет число заданий.

- [ ] **Step 7: Реализовать доску, проверку и поверхности**

`_video_board` возвращает `None`, если нет `task_id` или задания; иначе `src`, `question`, `answers_deadline`, `revealed` и `reference` только при `revealed and role != "team"`. В `open_route` **до создания партии** проверять: `video_question` и `len(list_tasks(...)) != 1` → `HTTPException(400, "в видео-конкурсе должно быть ровно одно задание")`. В `review` заменить `current_task(conn, run, contest, video)` на `current_task(conn, video)` и убрать `current_team`. В `video_reveal` вызывать `reveal(run)`. Удалить маршрут `video_next`. В `tasks_create` добавить `409`, если у видео-конкурса уже есть задание.

В шаблонах: из `master/video.html` убрать `video.index`, `video.count`, `video_team`, кнопку «Следующее видео»; показывать вопрос, превью и эталон при `video.revealed`. В `screen/video.html` добавить `<div class="video-reference" data-role="video-reference"></div>`. В `team/video_answer.html` заменить «Смотрим видео соперников» на «Смотрим видео».

В `screen.js` `renderVideo`: при `video.revealed` ставить `body.dataset.videoStage = "reference"`, очищать `src` и выводить `reference`; при `answers_deadline` — `"answers"`, иначе `"watch"`. В `screen.css` показывать `.timer` только в `[data-scene="video"][data-video-stage="answers"]`, а `.video-reference` — только в `reference`; видео скрывать в `reference`.

- [ ] **Step 8: Перевести seed и фикстуры на одно задание**

В `scripts/seed_demo.py` создать одно задание `{"video": "/media/demo.mp4", "question": "Видео-вопрос"}` / `{"reference": "Эталон"}`. В `tests/conftest.py` оставить в `contest_video` одно задание, убрать из `seeded_video` прежний конкурс, `set_computed` и `leader`. В `tests/test_video.py` удалить `test_video_queue_starts_with_leader`, переписать `test_reveal_shows_reference_answers` под `reference` и заменить проверку «Следующее видео» на «Показать эталон». В `tests/test_seed.py` добавить проверку, что у видео-конкурса ровно одно задание.

- [ ] **Step 9: Прогнать все тесты**

Run: `uv run pytest -q && uv run ruff check .`
Expected: PASS; старые тесты видео переписаны под новую доску.

- [ ] **Step 10: Показать дифф и закоммитить после согласования**

Run: `git diff --stat; git diff -- app/store/play.py app/web/video_flow.py app/web/views.py app/web/routes_master.py app/templates app/static app/scripts tests`
Wait for the user's go-ahead, then:

```bash
git add app/store/play.py app/web/video_flow.py app/web/views.py app/web/routes_master.py app/templates/master/video.html app/templates/screen app/templates/team/video_answer.html app/static/screen.js app/static/screen.css scripts/seed_demo.py tests/conftest.py tests/test_video.py tests/test_seed.py
git commit --no-gpg-sign -m "feat: один общий ролик в видео-конкурсе"
```

---

### Task 2: Светлый Bootstrap на пульте и у команд

**Files:**
- Create: `app/static/vendor/bootstrap/bootstrap.min.css`, `app/static/vendor/bootstrap/LICENSE`
- Modify: `app/templates/master/base.html`, `master/login.html`, `master/console.html`, `master/teams.html`, `master/review.html`, `master/video.html`, `master/quiz.html`, `master/voice.html`
- Modify: `app/templates/team/base.html`, `team/task_multi.html`, `team/task_single.html`, `team/task_text.html`, `team/quiz.html`, `team/video_answer.html`, `team/wait.html`, `team/done.html`
- Modify: `app/static/app.css`, `app/static/master.css`, `app/static/master.js`
- Test: `tests/test_offline_assets.py`, `tests/test_theme.py`

**Interfaces:**
- Consumes: существующие `data-role`, `data-deadline`, `data-server-now`, `data-points`, `#media-form`, `#answer-text`, `#counter`, `#finish`, `.quiz-cell[data-task]`, `#buzz` — селекторы JS не переименовывать.
- Produces: локальный `/static/vendor/bootstrap/bootstrap.min.css`; `data-bs-theme="light"` на `/master` и `/team`.
- Produces: обработчик `[data-media-upload]` в `master.js`: файл уходит в `/master/media`, путь пишется в `[data-media-target]`; при `data-media-append` добавляется строкой.

- [ ] **Step 1: Написать падающие тесты офлайна и темы**

```python
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_bootstrap_is_vendored_and_served(client):
    response = client.get("/static/vendor/bootstrap/bootstrap.min.css")
    assert response.status_code == 200
    assert len(response.content) > 100_000


def test_no_external_assets():
    paths = list(ROOT.glob("app/templates/**/*.html"))
    paths += [ROOT / "app/static/app.css", ROOT / "app/static/master.css", ROOT / "app/static/screen.css"]
    offenders = [
        str(path)
        for path in paths
        if "http://" in path.read_text(encoding="utf-8")
        or "https://" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []


async def test_light_theme_on_master_and_team(master_client, client, seeded_event):
    master = await master_client.get("/master")
    assert 'data-bs-theme="light"' in master.text
    assert "/static/vendor/bootstrap/bootstrap.min.css" in master.text
    team = await client.get(f"/team/{seeded_event['teams'][0].id}")
    assert 'data-bs-theme="light"' in team.text
```

- [ ] **Step 2: Прогнать — тесты падают**

Run: `uv run pytest tests/test_offline_assets.py tests/test_theme.py -q`
Expected: FAIL: файла Bootstrap нет, темы нет.

- [ ] **Step 3: Скачать Bootstrap 5.3.9 и лицензию**

```bash
mkdir -p app/static/vendor/bootstrap
curl -fsSL https://cdn.jsdelivr.net/npm/bootstrap@5.3.9/dist/css/bootstrap.min.css -o app/static/vendor/bootstrap/bootstrap.min.css
curl -fsSL https://cdn.jsdelivr.net/npm/bootstrap@5.3.9/LICENSE -o app/static/vendor/bootstrap/LICENSE
wc -c app/static/vendor/bootstrap/bootstrap.min.css
```

Ожидается размер больше 100 КБ. Дальше файлы только читаются приложением.

- [ ] **Step 4: Переписать базы, вход, существующие экраны и CSS**

`master/base.html`: `<html lang="ru" data-bs-theme="light">`, подключить Bootstrap, затем `app.css` и `master.css`; шапка `navbar navbar-expand bg-body border-bottom` с ссылками «Пульт», «Команды», «Конкурсы»; сохранить `data-role="phase"` и `data-role="timer"`. `team/base.html`: `data-bs-theme="light"`, `container py-3`; сохранить `team-score`, `dot` и `data-deadline`. `master/login.html` — карточка `card` по центру на `bg-body-tertiary`.

Переписать `master/console.html`, `teams.html`, `review.html`, `video.html`, `quiz.html`, `voice.html` на `card`, `table table-hover align-middle`, `row g-3`, `form-control`, `form-select`, `form-check`, `btn`; сохранить все имена полей и `data-*` из шага Interfaces. Переписать `team/*.html` на `container`, `form-check`, `btn-lg`; таймер оставить `.timer`, сетку «Свояка» — `.quiz-grid`, `.quiz-cell`.

`app.css`: убрать тёмные переменные, оставить компоненты команды на переменных Bootstrap (`--bs-body-color`, `--bs-border-color`, `--bs-secondary-bg`, `--bs-primary`, `--bs-body-bg`). `master.css`: оставить `.actions`, `.score-form`, `.extend`, `.reason` и точечные отступы. `screen.css` не трогать.

`master.js`: добавить обработчик `[data-media-upload]`:

```js
document.querySelectorAll('[data-media-upload]').forEach((input) => {
  input.addEventListener('change', async () => {
    const field = input.closest('[data-media-field]');
    const target = field && field.querySelector('[data-media-target]');
    const body = new FormData();
    body.append('file', input.files[0]);
    const response = await fetch('/master/media', { method: 'POST', body });
    if (!response.ok || !target) return;
    const data = await response.json();
    target.value = target.dataset.mediaAppend
      ? (target.value.trim() + '\n' + data.path).trim()
      : data.path;
  });
});
```

- [ ] **Step 5: Прогнать тесты и страницы**

Run: `uv run pytest tests/test_offline_assets.py tests/test_theme.py tests/test_auth.py tests/test_edit_teams_contests.py -q`
Expected: PASS. Затем `uv run pytest -q` — существующие тесты страниц зелёные.

- [ ] **Step 6: Показать дифф и закоммитить после согласования**

Показать `git diff --stat` и дифф шаблонов/CSS. После команды:

```bash
git add app/static/vendor app/static/app.css app/static/master.css app/static/master.js app/templates/master app/templates/team tests/test_offline_assets.py tests/test_theme.py
git commit --no-gpg-sign -m "feat: светлый Bootstrap на пульте и у команд"
```

---

### Task 3: Экран олимпиады

**Files:**
- Modify: `app/store/events.py` (добавить `update_event`)
- Create: `app/web/routes_config.py`
- Modify: `app/main.py` (include config router)
- Create: `app/templates/master/event.html`
- Modify: `app/templates/master/base.html` (ссылка «Олимпиада»), `master/console.html` (CTA при отсутствии олимпиады)
- Test: `tests/test_edit_event.py`

**Interfaces:**
- Consumes: `list_events(conn)`, `get_event(conn, event_id)`, `create_event(conn, name, date)`.
- Produces: `update_event(conn, event_id: str, name: str, date: str) -> Event`.
- Produces: `GET /master/event`, `POST /master/event`, `POST /master/event/{event_id}`.
- Produces: `routes_config.router` (`APIRouter`), подключается в `create_app`.

- [ ] **Step 1: Написать падающие тесты**

```python
from app.store.events import list_events


async def test_event_page_offers_creation(master_client):
    page = await master_client.get("/master/event")
    assert page.status_code == 200
    assert 'name="name"' in page.text


async def test_create_event(master_client, conn):
    response = await master_client.post(
        "/master/event",
        data={"name": "Олимпиада 2027", "date": "2027-03-01"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert [(e.name, e.date) for e in list_events(conn)] == [("Олимпиада 2027", "2027-03-01")]


async def test_second_event_rejected(master_client, seeded_event):
    response = await master_client.post(
        "/master/event",
        data={"name": "Ещё одна", "date": "2027-03-01"},
        follow_redirects=False,
    )
    assert response.status_code == 409


async def test_update_event(master_client, conn, seeded_event):
    response = await master_client.post(
        f"/master/event/{seeded_event['event'].id}",
        data={"name": "Новое имя", "date": "2026-12-21"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    updated = next(e for e in list_events(conn) if e.id == seeded_event["event"].id)
    assert (updated.name, updated.date) == ("Новое имя", "2026-12-21")


async def test_bad_date_rejected(master_client, conn):
    response = await master_client.post(
        "/master/event", data={"name": "X", "date": "31.12.2026"}, follow_redirects=False
    )
    assert response.status_code == 400
    assert list_events(conn) == []
```

- [ ] **Step 2: Прогнать — падает**

Run: `uv run pytest tests/test_edit_event.py -q`
Expected: FAIL: маршрута `/master/event` нет, `update_event` нет.

- [ ] **Step 3: Реализовать store и маршруты**

`update_event` обновляет `name` и `date`, коммитит, возвращает `get_event`; при отсутствии — `KeyError`. В `routes_config.py` (импорт `from datetime import date`):

```python
router = APIRouter()

def _events(conn):
    rows = list_events(conn)
    return rows[-1] if rows else None

def _iso_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise HTTPException(status_code=400, detail="дата — ГГГГ-ММ-ДД") from None
```

`GET /master/event` передаёт `event`; `POST /master/event` при `list_events(conn)` → 409 «олимпиада уже заведена — правьте текущую», иначе проверяет непустое имя и дату, вызывает `create_event`, редиректит. `POST /master/event/{event_id}` проверяет существование, имя и дату, вызывает `update_event`, редиректит. Обе формы отправляют `name` и `date`.

`app/main.py`: импортировать и подключить `config_router` между `master_router` и `results_router`.

- [ ] **Step 4: Сделать шаблон и ссылку**

`master/event.html`: карточка с формой `name`/`date` (при существующей олимпиаде — правка, иначе создание). В `master/base.html` добавить ссылку «Олимпиада» на `/master/event`. В `master/console.html` при отсутствии олимпиады показать кнопку «Завести олимпиаду».

- [ ] **Step 5: Прогнать тесты**

Run: `uv run pytest tests/test_edit_event.py tests/test_auth.py -q`
Expected: PASS.

- [ ] **Step 6: Показать дифф и закоммитить после согласования**

```bash
git add app/store/events.py app/web/routes_config.py app/main.py app/templates/master/event.html app/templates/master/base.html app/templates/master/console.html tests/test_edit_event.py
git commit --no-gpg-sign -m "feat: экран олимпиады в пульте"
```

---

### Task 4: Рубрики конкурсов в пульте

**Files:**
- Create: `app/web/config_forms.py`
- Modify: `app/web/routes_config.py` (перенести из `routes_master.py` маршруты конкурсов)
- Modify: `app/web/routes_master.py` (удалить `contests_page`, `contests_create`, `contests_update`, `contests_delete`, `_int_field`)
- Modify: `app/templates/master/contests.html`
- Test: `tests/test_edit_contest_rubric.py`
- Modify: `tests/test_edit_teams_contests.py` (убрать тест `test_bad_rubric_json_rejected`)

**Interfaces:**
- Consumes: `get_contest`, `list_contests`, `create_contest`, `update_contest`, `delete_contest`; `DEFAULT_MATRIX`, `MANUAL_RUBRICS`, `DEFAULT_PLACE_POINTS`.
- Produces: `parse_rubric(kind: str, form: FormData, existing: dict) -> dict`.
- Produces: `contest_view(contest) -> dict` с ключами `contest`, `matrix` (16 ключей `"h,m"`), `places` (8 чисел), `allowed` (список), `slides` (dict), `images_text` (str), `voice` (list).
- Produces: маршруты `/master/contests*` в `routes_config.router`; `_int_field` остаётся в `routes_config`.

- [ ] **Step 1: Написать падающие тесты**

```python
from app.store.content import get_contest, update_contest


async def test_matrix_saved(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    response = await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "matrix-3-0": "5"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert get_contest(conn, contest.id).rubric["matrix"]["3,0"] == 5


async def test_places_saved(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    data = {"title": contest.title}
    data |= {f"place-{i}": str(10 - i) for i in range(8)}
    await master_client.post(f"/master/contests/{contest.id}", data=data, follow_redirects=False)
    assert get_contest(conn, contest.id).rubric["places"] == list(range(10, 2, -1))


async def test_allowed_saved(master_client, conn, seeded_event):
    contest = seeded_event["c2"]
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "allowed": "6,3,0"},
        follow_redirects=False,
    )
    assert get_contest(conn, contest.id).rubric["allowed"] == [6, 3, 0]


async def test_unknown_rubric_keys_preserved(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    update_contest(conn, contest.id, rubric={"extra": {"keep": 1}})
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "matrix-0-0": "-3"},
        follow_redirects=False,
    )
    assert get_contest(conn, contest.id).rubric["extra"] == {"keep": 1}


async def test_bad_matrix_cell_rejected(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    response = await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "matrix-0-0": "abc"},
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert get_contest(conn, contest.id).rubric == contest.rubric
```

- [ ] **Step 2: Прогнать — падает**

Run: `uv run pytest tests/test_edit_contest_rubric.py -q`
Expected: FAIL: поля `matrix-*`, `place-*`, `allowed` не читаются.

- [ ] **Step 3: Реализовать `parse_rubric` и `contest_view`**

`parse_rubric` копирует `existing`, затем по виду: `multi_choice3` заполняет `matrix` ключами `f"{h},{m}"` для `h, m in 0..3` из полей `matrix-{h}-{m}`, а при отсутствии поля берёт значение по умолчанию (`DEFAULT_MATRIX`, клетка `(0,0)` — `-3`, остальные — `h - m`); `quiz_board` — `places` из `place-0..7` с умолчаниями из `DEFAULT_PLACE_POINTS`; `free_text`/`video_question` — `allowed` из строки `allowed` (пустая строка → `[]`, отсутствие поля — оставить как было); остальные виды ничего не меняют. Неизвестные ключи остаются. Нечисловое значение → `ValueError("ожидалось целое")`.

`contest_view` подставляет значения по умолчанию: клетка `(0,0)` — `-3`, остальные — `h - m`; `places` — `DEFAULT_PLACE_POINTS`, дополненный нулями до 8; `allowed` — `MANUAL_RUBRICS.get(kind, [])`; `slides` и `voice` — из `contest.payload`.

- [ ] **Step 4: Перенести маршруты и переписать страницу**

Удалить из `routes_master.py` четыре маршрута конкурсов и `_int_field`; добавить их в `routes_config.py` с `await request.form()`, вызовом `parse_rubric` и `update_contest(..., rubric=...)`. `parse_rubric` и `parse_payload` оборачивать в `try/except ValueError` и отдавать `HTTPException(400, str(error))`. `contests_page` передаёт `views=[contest_view(c) for c in contests]`. Переписать `master/contests.html` на Bootstrap: карточка на конкурс, поля названия/таймингов/раунда/порядка, таблица матрицы 4×4 для `multi_choice3`, восемь полей мест для `quiz_board`, поле `allowed` для ручных видов, ссылка «Задания», удаление, форма создания.

- [ ] **Step 5: Прогнать тесты**

Run: `uv run pytest tests/test_edit_contest_rubric.py tests/test_edit_teams_contests.py tests/test_results.py tests/test_grading.py -q`
Expected: PASS; `test_edit_contest_timings` работает через новую форму.

- [ ] **Step 6: Показать дифф и закоммитить после согласования**

```bash
git add app/web/config_forms.py app/web/routes_config.py app/web/routes_master.py app/templates/master/contests.html tests/test_edit_contest_rubric.py tests/test_edit_teams_contests.py
git commit --no-gpg-sign -m "feat: рубрики конкурсов в пульте"
```

---

### Task 5: Слайдшоу и реплики голоса

**Files:**
- Modify: `app/web/config_forms.py` (добавить `parse_payload`)
- Modify: `app/web/routes_config.py` (вызывать `parse_payload`)
- Modify: `app/templates/master/contests.html` (секции слайдшоу и голоса)
- Test: `tests/test_edit_contest_payload.py`

**Interfaces:**
- Produces: `parse_payload(form: FormData, existing: dict) -> dict`.
- Form fields: `slides_images` (textarea, путь на строку), `slides_seconds`, `slides_loop`; `voice_id`, `voice_text`, `voice_src` (параллельные списки).

- [ ] **Step 1: Написать падающие тесты**

```python
from app.store.content import get_contest, update_contest


async def test_slides_saved(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={
            "title": contest.title,
            "slides_images": "/media/a.png\n\n/media/b.png",
            "slides_seconds": "5",
            "slides_loop": "on",
        },
        follow_redirects=False,
    )
    slides = get_contest(conn, contest.id).payload["slides"]
    assert slides == {"images": ["/media/a.png", "/media/b.png"], "seconds": 5, "loop": True}


async def test_voice_rows_saved_with_ids(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={
            "title": contest.title,
            "voice_id": ["", ""],
            "voice_text": ["Правила", "Начали"],
            "voice_src": ["/media/rules.mp3", ""],
        },
        follow_redirects=False,
    )
    voice = get_contest(conn, contest.id).payload["voice"]
    assert voice == [
        {"id": "voice-1", "text": "Правила", "src": "/media/rules.mp3"},
        {"id": "voice-2", "text": "Начали", "src": ""},
    ]


async def test_unknown_payload_keys_preserved(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    update_contest(conn, contest.id, payload={"extra": {"keep": 1}})
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "slides_images": "", "slides_seconds": "8"},
        follow_redirects=False,
    )
    assert get_contest(conn, contest.id).payload["extra"] == {"keep": 1}


async def test_zero_slide_seconds_rejected(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    response = await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "slides_images": "", "slides_seconds": "0"},
        follow_redirects=False,
    )
    assert response.status_code == 400
```

- [ ] **Step 2: Прогнать — падает**

Run: `uv run pytest tests/test_edit_contest_payload.py -q`
Expected: FAIL: `payload.slides` и `payload.voice` не сохраняются.

- [ ] **Step 3: Реализовать `parse_payload`**

Копировать `existing`; если в форме есть `slides_images`, собрать непустые строки в `images`, проверить `seconds >= 1` (иначе `ValueError`), собрать `slides` из старых значений и записать. Если есть `voice_text`, пройти по параллельным спискам через `itertools.zip_longest(..., fillvalue="")`, пропустить полностью пустые строки, пустой `id` заменить на `voice-{n}`; записать `voice`. Остальные ключи не трогать.

- [ ] **Step 4: Добавить секции в форму конкурса**

В карточку конкурса добавить `fieldset` «Слайдшоу»: `textarea name="slides_images"`, `input type="number" name="slides_seconds" min="1"`, `form-check` `slides_loop`, виджет загрузки в обёртке `[data-media-field]` с `data-media-target` и `data-media-append`. И `fieldset` «Голос»: строки `voice_id` (hidden), `voice_text`, `voice_src`, три пустые строки снизу; у `voice_src` — виджет загрузки в такой же обёртке.

- [ ] **Step 5: Прогнать тесты**

Run: `uv run pytest tests/test_edit_contest_payload.py tests/test_screen.py -q`
Expected: PASS; слайдшоу на экране читается из сохранённого `payload`.

- [ ] **Step 6: Показать дифф и закоммитить после согласования**

```bash
git add app/web/config_forms.py app/web/routes_config.py app/templates/master/contests.html tests/test_edit_contest_payload.py
git commit --no-gpg-sign -m "feat: слайдшоу и голос в пульте"
```

---

### Task 6: Формы заданий — утверждения и свободный текст

**Files:**
- Modify: `app/web/config_forms.py` (добавить `build_task`, `task_items`)
- Modify: `app/web/routes_config.py` (перенести маршруты заданий, использовать `build_task`)
- Modify: `app/web/routes_master.py` (удалить `tasks_page`, `tasks_create`, `tasks_update`, `tasks_delete`, `_json_object`, `_validate_task`)
- Modify: `app/templates/master/tasks.html`
- Test: `tests/test_edit_tasks.py`

**Interfaces:**
- Produces: `build_task(kind: str, form: FormData, existing_payload: dict | None = None, existing_answer: dict | None = None) -> tuple[dict, dict]`.
- Produces: `task_items(payload: dict) -> list[dict]` — `payload.get("items") or payload.get("options") or []`.
- Form fields: `no`; multi — `note`, `portrait`, `statement_id[]`, `statement_text[]`, `correct[]` (индексы отмеченных строк); free — `prompt`, `images` (textarea), `reference`.
- IDs: созданные утверждения получают `s1…sN`, существующие сохраняют свои.

- [ ] **Step 1: Написать падающие тесты**

```python
from app.store.content import get_task, list_tasks, update_task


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
    task = [t for t in list_tasks(conn, contest.id) if t.no == 4][0]
    assert task.payload["statements"] == [
        {"id": "s1", "text": "Первое"},
        {"id": "s2", "text": "Второе"},
    ]
    assert task.answer["correct"] == ["s1"]


async def test_update_multi_choice_preserves_ids_and_unknown_keys(
    master_client, conn, seeded_c1
):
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
    task = [t for t in list_tasks(conn, contest.id) if t.no == 2][0]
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
    task = [t for t in list_tasks(conn, contest.id) if t.no == 5][0]
    assert len(task.payload["statements"]) == 1


async def test_multi_choice_without_correct_rejected(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    response = await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={"no": "6", "statement_text": ["A"], "statement_id": [""]},
        follow_redirects=False,
    )
    assert response.status_code == 400
```

- [ ] **Step 2: Прогнать — падает**

Run: `uv run pytest tests/test_edit_tasks.py -q`
Expected: FAIL: маршруты ждут JSON `payload`/`answer`.

- [ ] **Step 3: Реализовать `build_task` для multi и free**

`build_task` копирует `existing_payload`/`existing_answer`. Для `multi_choice3` собирает утверждения по `statement_text`, сохраняя непустые `statement_id`, иначе выдаёт следующий свободный `sN`; отбрасывает пустые строки; переводит индексы `correct` в id; при отсутствии утверждений или верных — `ValueError` с русским текстом. `note` и `portrait` записывает при непустом значении, иначе удаляет ключ. Для `free_text` пишет `prompt`, `images` (непустые строки), `answer.reference`; пустой эталон — `ValueError`. Остальные ключи сохраняет. Маршруты вызывают `build_task` в `try/except ValueError` и отдают `HTTPException(400, str(error))`.

- [ ] **Step 4: Перенести маршруты и переписать страницу**

Маршруты заданий из `routes_master.py` перенести в `routes_config.py`; `tasks_create`/`tasks_update` вызывают `build_task`, затем `_validate_task` (перенести в `routes_config` или `config_forms`). `_json_object` удалить. `no` при создании: если поле пустое, максимальный + 1; при правке — обязательное. `tasks_page` передаёт `views` с `task` и `items=task_items(task.payload)`, плюс `contest`.

`master/tasks.html`: Bootstrap-карточка на задание; общие поля `no` и удаление; для `multi_choice3` — `note`, `portrait` с виджетом загрузки в обёртке `[data-media-field]`, три строки утверждений с hidden `statement_id`, текстом и `form-check` `correct`; для `free_text` — `prompt`, `images` с `data-media-append`, `reference`. Форма создания — те же поля с тремя пустыми строками. JSON-поля убрать.

- [ ] **Step 5: Прогнать тесты**

Run: `uv run pytest tests/test_edit_tasks.py tests/test_team_text.py tests/test_team_c1.py -q`
Expected: PASS; страницы заданий и команды рендерятся.

- [ ] **Step 6: Показать дифф и закоммитить после согласования**

```bash
git add app/web/config_forms.py app/web/routes_config.py app/web/routes_master.py app/templates/master/tasks.html tests/test_edit_tasks.py
git commit --no-gpg-sign -m "feat: формы заданий в пульте"
```

---

### Task 7: Формы «Пятый лишний», «Свояк» и видео

**Files:**
- Modify: `app/web/config_forms.py` (ветки `single_choice`, `quiz_board`, `video_question`)
- Modify: `app/web/routes_config.py` (запрет второго видео-задания)
- Modify: `app/templates/master/tasks.html` (остальные формы)
- Modify: `app/templates/team/task_single.html`, `app/web/routes_team.py` (передавать `items`)
- Test: `tests/test_edit_tasks_kinds.py`

**Interfaces:**
- Form fields: single — `prompt`, `item_id[]`, `item_text[]`, `correct_index` (индекс); quiz — `category`, `value`, `question`, `answer_text`; video — `video`, `question`, `reference`.
- `build_task` для `single_choice` читает старые `options` через `task_items`, пишет только `items`, удаляет `options`.
- `routes_team._page` кладёт `items=task_items(task.payload)` при `single_choice`.

- [ ] **Step 1: Написать падающие тесты**

```python
from app.store.content import create_contest, create_task, get_task, list_tasks
from app.store.play import open_contest, start_run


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
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={"no": "1", "item_id": ["a"], "item_text": ["Алкалоз"], "correct_index": "0"},
        follow_redirects=False,
    )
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
    task = [t for t in list_tasks(conn, contest_quiz.id) if t.no == 3][0]
    assert task.payload == {
        "category": "Б",
        "value": 20,
        "question": "Вопрос?",
        "answer_text": "Ответ",
    }


async def test_video_task_from_form_and_second_rejected(
    master_client, conn, event
):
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
```

- [ ] **Step 2: Прогнать — падает**

Run: `uv run pytest tests/test_edit_tasks_kinds.py -q`
Expected: FAIL: ветки не реализованы, страница команды не видит `options`.

- [ ] **Step 3: Реализовать ветки и отображение**

Добавить в `build_task`: `single_choice` собирает `items` из `item_text`, сохраняя `item_id`, верный — по `correct_index`; `quiz_board` пишет `category`, `value` (целое > 0, иначе `ValueError`), `question`, `answer_text`; `video_question` — `video`, `question`, `reference`. В `routes_config.tasks_create` для видео-конкурса с существующим заданием отвечать 409. В `routes_team._page` положить `items=task_items(task.payload) if task else []` в контекст; `team/task_single.html` заменить `task.payload.items` на `items`.

- [ ] **Step 4: Добавить формы в шаблон**

`master/tasks.html`: для `single_choice` — `prompt`, три строки `item_id`/`item_text` с radio `correct_index`; для `quiz_board` — `category`, `value` (number min 1), `question`, `answer_text`; для `video_question` — `video` с загрузкой, `question`, `reference`; форма создания скрыта, если видео-задание уже есть.

- [ ] **Step 5: Прогнать тесты**

Run: `uv run pytest tests/test_edit_tasks_kinds.py tests/test_edit_tasks.py tests/test_team_text.py tests/test_quiz.py -q`
Expected: PASS.

- [ ] **Step 6: Показать дифф и закоммитить после согласования**

```bash
git add app/web/config_forms.py app/web/routes_config.py app/templates/master/tasks.html app/templates/team/task_single.html app/web/routes_team.py tests/test_edit_tasks_kinds.py
git commit --no-gpg-sign -m "feat: остальные виды заданий в пульте"
```

---

### Task 8: Медиатека и загрузка аудио

**Files:**
- Modify: `app/web/media.py` (аудио)
- Modify: `app/web/routes_config.py` (перенести `/master/media`, добавить `/master/media/upload` и страницу)
- Modify: `app/web/routes_master.py` (удалить `media_upload`)
- Create: `app/templates/master/media.html`
- Modify: `app/templates/master/base.html` (ссылка «Медиа»), `app/static/master.js` (копирование пути)
- Test: `tests/test_media_library.py`

**Interfaces:**
- `save_upload(upload: UploadFile, media_dir: Path) -> dict` принимает `image/`, `video/`, `audio/`; суффиксы `.png .jpg .jpeg .gif .webp .svg .mp4 .webm .mov .m4v .mp3 .wav .ogg .m4a .aac`.
- Produces: `GET /master/media` (страница), `POST /master/media/upload` (форма, редирект), `POST /master/media` (JSON, для встроенных форм).
- `GET /master/media` передаёт `files=[{"name","size","url","size_kb"}]`.

- [ ] **Step 1: Написать падающие тесты**

```python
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
```

- [ ] **Step 2: Прогнать — падает**

Run: `uv run pytest tests/test_media_library.py -q`
Expected: FAIL: `audio/mpeg` отклоняется, страницы нет.

- [ ] **Step 3: Расширить `media.py` и маршруты**

Добавить `audio/` в `ALLOWED_TYPES` и аудио-суффиксы. Перенести JSON-маршрут `/master/media` из `routes_master.py` в `routes_config.py`. Добавить `GET /master/media` со списком файлов каталога (сортировка по `mtime` убыв.) и `POST /master/media/upload` с `File()` и редиректом.

- [ ] **Step 4: Сделать страницу и кнопку копирования**

`master/media.html`: таблица «имя, размер, ссылка, путь, копировать», форма загрузки `enctype="multipart/form-data" action="/master/media/upload"`. В `base.html` ссылка «Медиа». В `master.js` добавить обработчик `[data-copy]` с `navigator.clipboard.writeText(button.dataset.copy)`.

- [ ] **Step 5: Прогнать тесты**

Run: `uv run pytest tests/test_media_library.py tests/test_edit_tasks.py -q`
Expected: PASS; старые загрузки PNG/HTML-отказ работают.

- [ ] **Step 6: Показать дифф и закоммитить после согласования**

```bash
git add app/web/media.py app/web/routes_config.py app/web/routes_master.py app/templates/master/media.html app/templates/master/base.html app/static/master.js tests/test_media_library.py
git commit --no-gpg-sign -m "feat: медиатека и загрузка аудио"
```

---

### Task 9: Сброс партии и журнал

**Files:**
- Modify: `app/store/play.py` (добавить `reset_run`, `list_audit`)
- Modify: `app/web/routes_master.py` (`POST /master/run/reset`, заголовок текущего конкурса)
- Modify: `app/web/routes_config.py` (`GET /master/audit`)
- Modify: `app/web/broadcast.py` (`broadcast_idle`)
- Modify: `app/templates/master/console.html` (кнопка сброса, название конкурса), `master/base.html` (ссылка «Журнал»)
- Create: `app/templates/master/audit.html`
- Test: `tests/test_reset_run.py`, `tests/test_audit.py`

**Interfaces:**
- Produces: `reset_run(conn, run: Run, now: float | None = None) -> None` — пишет `run_reset` и удаляет запись `runs` (каскад чистит ответы, баллы, фиксации); контент не трогает.
- Produces: `list_audit(conn, limit: int = 200) -> list[dict]` — `id, run_id, at, actor, kind, payload`.
- Produces: `broadcast_idle(app: FastAPI) -> None` — публикует `idle` экрану и пульту.
- Produces: `GET /master/audit`, `POST /master/run/reset`.

- [ ] **Step 1: Написать падающие тесты**

```python
from app.store.content import get_task, list_tasks
from app.store.play import find_run, last_audit, score_for, set_computed


async def test_reset_removes_run_and_scores(master_client, conn, seeded_open):
    run, contest = seeded_open["run"], seeded_open["c1"]
    team = seeded_open["teams"][0]
    set_computed(conn, run.id, contest.id, team.id, 5, now=1000.0)
    response = await master_client.post("/master/run/reset", follow_redirects=False)
    assert response.status_code == 303
    assert find_run(conn, seeded_open["event"].id) is None
    assert score_for(conn, run.id, contest.id, team.id) is None
    assert last_audit(conn)["kind"] == "run_reset"


async def test_reset_keeps_content_and_allows_task_delete(master_client, conn, seeded_open):
    contest = seeded_open["c1"]
    task = list_tasks(conn, contest.id)[0]
    blocked = await master_client.post(f"/master/tasks/{task.id}/delete", follow_redirects=False)
    assert blocked.status_code == 409
    await master_client.post("/master/run/reset", follow_redirects=False)
    allowed = await master_client.post(f"/master/tasks/{task.id}/delete", follow_redirects=False)
    assert allowed.status_code == 303
    assert get_task(conn, task.id) is None


async def test_reset_without_run_is_404(master_client, seeded_event):
    response = await master_client.post("/master/run/reset", follow_redirects=False)
    assert response.status_code == 404


async def test_audit_page_lists_reset(master_client, conn, seeded_open):
    await master_client.post("/master/run/reset", follow_redirects=False)
    page = await master_client.get("/master/audit")
    assert page.status_code == 200 and "run_reset" in page.text
```

- [ ] **Step 2: Прогнать — падает**

Run: `uv run pytest tests/test_reset_run.py tests/test_audit.py -q`
Expected: FAIL: маршрутов и функций нет.

- [ ] **Step 3: Реализовать store, маршруты и рассылку**

`reset_run`: `audit(conn, run.id, "master", "run_reset", {})`; `DELETE FROM runs WHERE id = ?`; `commit`. `list_audit` читает последние `limit` записей по `id DESC` и разбирает `payload`. `broadcast_idle` публикует экрану `{"phase": "idle", "server_now": time.time(), "teams": [], "contest": None, "slides": None}` и пульту `{"phase": "idle", "server_now": time.time(), "work_remaining": 0}`. Маршрут сброса берёт активную партию (`_active_run`), вызывает `reset_run`, `broadcast_idle`, редиректит.

- [ ] **Step 4: Обновить пульт и сделать журнал**

В `console.html` показывать название текущего конкурса (передать `current_contest` из маршрута или найти по `run.state.contest_id`), кнопку «Сбросить партию» с `onsubmit="return confirm('Сбросить партию? Ответы и баллы будут удалены.')"`. В `base.html` добавить «Журнал». `audit.html` — таблица времени, вида, автора и `<pre>` с payload.

- [ ] **Step 5: Прогнать тесты**

Run: `uv run pytest tests/test_reset_run.py tests/test_audit.py tests/test_results.py tests/test_edit_tasks.py -q`
Expected: PASS.

- [ ] **Step 6: Показать дифф и закоммитить после согласования**

```bash
git add app/store/play.py app/web/routes_master.py app/web/routes_config.py app/web/broadcast.py app/templates/master/console.html app/templates/master/base.html app/templates/master/audit.html tests/test_reset_run.py tests/test_audit.py
git commit --no-gpg-sign -m "feat: сброс партии и журнал"
```

---

### Task 10: Страница ошибок пульта

**Files:**
- Modify: `app/main.py`
- Create: `app/templates/master/error.html`
- Test: `tests/test_errors.py`

**Interfaces:**
- Produces: обработчик `StarletteHTTPException`: для путей `/master*`, кроме `/master/media`, отдаёт HTML-страницу с `detail` и статусом; остальные — прежний JSON `{"detail": ...}`.

- [ ] **Step 1: Написать падающие тесты**

```python
async def test_master_error_is_html(master_client):
    response = await master_client.get("/master/contest/nope/review")
    assert response.status_code == 404
    assert "text/html" in response.headers["content-type"]
    assert "конкурс не найден" in response.text


async def test_media_error_stays_json(master_client):
    response = await master_client.post(
        "/master/media", files={"file": ("x.html", b"<script>", "text/html")}
    )
    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/json")
    assert "detail" in response.json()


async def test_team_error_stays_json(client):
    response = await client.get("/team/nope")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
```

- [ ] **Step 2: Прогнать — падает**

Run: `uv run pytest tests/test_errors.py -q`
Expected: FAIL: пульт отдаёт JSON.

- [ ] **Step 3: Реализовать обработчик и шаблон**

В `create_app` зарегистрировать `@app.exception_handler(StarletteHTTPException)`: при `path.startswith("/master") and path != "/master/media"` вернуть `templates.TemplateResponse(request, "master/error.html", {"request": request, "status": exc.status_code, "detail": exc.detail}, status_code=exc.status_code)`; иначе `JSONResponse({"detail": exc.detail}, status_code=exc.status_code)`. Шаблон — Bootstrap-карточка с кодом, текстом и ссылкой «Назад».

- [ ] **Step 4: Прогнать тесты**

Run: `uv run pytest tests/test_errors.py tests/test_master_control.py tests/test_edit_tasks.py -q`
Expected: PASS; существующие проверки кодов 400/409 не меняются.

- [ ] **Step 5: Показать дифф и закоммитить после согласования**

```bash
git add app/main.py app/templates/master/error.html tests/test_errors.py
git commit --no-gpg-sign -m "feat: страница ошибок пульта"
```

---

### Task 11: Документация и финальные гейты

**Files:**
- Modify: `docs/runbook.md`, `README.md`
- Modify: `docs/superpowers/specs/2026-12-03-olympiad-lan-design.md` (§8.3 конкурс 5, §9 допущение о конкурсе 5)

**Interfaces:**
- Нет новых программных интерфейсов.

- [ ] **Step 1: Обновить базовую спецификацию**

В §8.3 заменить абзац про конкурс 5 на один общий ролик: 15 минут, один ролик и один вопрос на всех, показ на проекторе, общее окно ответов 3 минуты, затем эталон, ручные 5–0. В §9 заменить допущение «у каждой команды свой видео-вопрос» на «один общий видео-вопрос на всех (подтверждено 2026-12-11)».

- [ ] **Step 2: Обновить runbook и README**

Runbook: подготовка через пульт (олимпиада, команды, конкурсы, слайдшоу, голос, задания, медиатека), конкурс 5 (открыть, открыть ответы, показать эталон), сброс партии, журнал, загрузка аудио, локальный Bootstrap. README: конфигурация из браузера, светлый Bootstrap без интернета, один ролик в конкурсе 5.

- [ ] **Step 3: Финальные гейты**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты PASS, ruff без замечаний.

- [ ] **Step 4: Показать дифф и закоммитить после согласования**

```bash
git add docs/runbook.md README.md docs/superpowers/specs/2026-12-03-olympiad-lan-design.md
git commit --no-gpg-sign -m "docs: обновить runbook и спецификацию"
```
