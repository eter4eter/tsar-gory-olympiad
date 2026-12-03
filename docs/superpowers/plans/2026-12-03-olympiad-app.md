# Приложение олимпиады в локальной сети — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Приложение, которое проводит олимпиаду из пяти конкурсов в локальной сети: команды пишут ответы на ноутбуках, ведущий ведёт и оценивает с master-машины, проектор показывает зал.

**Architecture:** Один процесс FastAPI на master-машине, SQLite рядом, Jinja-шаблоны для страниц, POST/redirect для действий и SSE для живых обновлений. Клиент ничего не считает: сервер отдаёт снимок состояния с дедлайнами по стенным часам, клиент рисует. Игровая логика (таймеры, перехват, начисление) — чистые функции в `app/domain`, работа с базой — в `app/store`, HTTP — в `app/web`.

**Tech Stack:** Python 3.12, uv, FastAPI, uvicorn, Jinja2, SQLite (stdlib `sqlite3`), SSE через `StreamingResponse`, pytest + httpx, ruff. HTMX не используется: страницы серверные, живое обновление — SSE и небольшой JS.

**Spec:** `docs/superpowers/specs/2026-12-03-olympiad-lan-design.md`

## Global Constraints

- Python 3.12+, зависимости ставятся через `uv`; `uv run pytest -q` и `uv run ruff check .` зелёные перед каждым коммитом.
- Интернет в бою не нужен: шрифты, картинки, видео и звук — локальные файлы; CDN и внешних запросов нет.
- SQLite в WAL, файл `data/olympiad.sqlite3`, медиа в `media/`. Весь SQL — только в `app/db.py` и `app/store/`.
- Время, порядок нажатий и баллы считает сервер. Клиент не хранит авторитетного состояния.
- Интерфейс на русском; проектор 1920×1080; команд и ноутбуков — до восьми.
- На ноутбуках команд — только браузер, ничего не устанавливается и не настраивается под конкурс.
- Ручная правка балла — абсолютное значение с причиной, автором и временем; попадает в журнал.

## Review Focus

Проверяем в тестах, потому что именно здесь ошибка тихо ломает вечер:

1. Дедлайн и черновик: команда печатала текст, время вышло — сохраняется последний черновик, а не пустой ответ (задача 8).
2. Двойное и опоздавшее нажатие «пробел»: побеждает первое по времени прихода на сервер, повторное игнорируется (задача 16).
3. Перевод очков в места: ничьи, все отрицательные, команд меньше восьми (задача 6).
4. Перезагрузка страницы команды посреди работы: та же фаза, тот же остаток, собственный сохранённый ответ (задачи 9 и 12).
5. `/master` без PIN: правка баллов недоступна (задача 10).

---

### Задача 1: Каркас проекта и health

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `app/__init__.py`, `app/config.py`, `app/main.py`, `tests/conftest.py`, `tests/test_health.py`

**Interfaces:**
- Produces: `Settings(db_path: Path, media_dir: Path, pin: str, port: int)`, `load_settings(env: Mapping[str, str] = os.environ) -> Settings`, `create_app(settings: Settings | None = None) -> FastAPI`.

- [ ] **Шаг 1. Тест**

```python
# tests/test_health.py
async def test_health(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True}
```

- [ ] **Шаг 2. Прогон** — `uv run pytest tests/test_health.py -q`, ожидаем FAIL (нет `create_app`).

- [ ] **Шаг 3. Реализация.** `pyproject.toml`: зависимости `fastapi`, `uvicorn`, `jinja2`, `python-multipart`; dev — `pytest`, `httpx`, `ruff`; `[tool.pytest.ini_options] testpaths = ["tests"]`; `[tool.ruff] line-length = 100`. `Settings` — frozen dataclass, дефолты: `data/olympiad.sqlite3`, `media`, pin из `OLYMPIAD_PIN` иначе `"2468"`, порт `8000`. `create_app` создаёт `FastAPI`, вешает `GET /api/health`. `tests/conftest.py` даёт фикстуры `settings` (на `tmp_path`), `app`, `client` (`httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test")`).

- [ ] **Шаг 4. Прогон** — тот же тест, ожидаем PASS.

- [ ] **Шаг 5. Коммит** — если репозитория ещё нет, `git init`; затем `git add -A && git commit -m "chore: каркас приложения и health"`.

---

### Задача 2: Схема базы и соединение

**Files:**
- Create: `app/db.py`, `app/schema.sql`, `tests/test_db.py`

**Interfaces:**
- Consumes: `Settings.db_path`.
- Produces: `connect(path: str | Path) -> sqlite3.Connection` (Row factory, `PRAGMA foreign_keys=ON`, `journal_mode=WAL`), `init_db(path: str | Path) -> None`.

Таблицы: `events`, `teams`, `contests`, `tasks`, `runs`, `assignments`, `attempts`, `scores`, `frozen`, `audit`. Ключи и поля — как в спеке §8.2; JSON-поля хранятся текстом (`rubric`, `payload`, `answer`, `state`).

- [ ] **Шаг 1. Тест**

```python
def test_init_twice_and_foreign_keys(tmp_path):
    path = tmp_path / "db.sqlite3"
    init_db(path); init_db(path)
    conn = connect(path)
    tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"teams", "contests", "tasks", "runs", "attempts", "scores", "audit"} <= tables
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO teams(id,event_id,name) VALUES('t1','missing','X')")
```

- [ ] **Шаг 2. Прогон** — `uv run pytest tests/test_db.py -q`, ожидаем FAIL.

- [ ] **Шаг 3. Реализация.** `schema.sql` — `CREATE TABLE IF NOT EXISTS` для всех таблиц; `attempts` с первичным ключом `(run_id, contest_id, team_id)` и колонками `task_id`, `answer`, `submitted`, `updated_at`; `scores` с `(run_id, contest_id, team_id)`, `computed`, `override`, `reason`, `updated_at`.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: схема базы и соединение"`.

---

### Задача 3: Хранилище команд и олимпиады

**Files:**
- Create: `app/domain/models.py`, `app/store/__init__.py`, `app/store/events.py`, `app/store/teams.py`, `tests/test_store_teams.py`

**Interfaces:**
- Consumes: `connect`.
- Produces: `Event(id, name, date)`, `Team(id, event_id, name, faculty, color, position, machine_ip)`; `create_event(conn, name, date) -> Event`; `list_events(conn) -> list[Event]`; `create_team(conn, event_id, name, faculty="", color="#888888", machine_ip=None) -> Team`; `list_teams(conn, event_id) -> list[Team]` (по `position`); `update_team(conn, team_id, **fields) -> Team`; `delete_team(conn, team_id) -> None`; `team_by_code(conn, code) -> Team | None`; `team_by_ip(conn, event_id, ip) -> Team | None`.

- [ ] **Шаг 1. Тест**

```python
def test_team_crud_and_ip(conn):
    ev = create_event(conn, "Олимпиада 2026", "2026-12-20")
    a = create_team(conn, ev.id, "КОСМОСТАРZ", "3 факультет", "#E4B04A", "10.0.0.11")
    b = create_team(conn, ev.id, "РОСЗДРАВКОМИТЕТ", "4 факультет")
    assert [t.name for t in list_teams(conn, ev.id)] == ["КОСМОСТАРZ", "РОСЗДРАВКОМИТЕТ"]
    assert team_by_ip(conn, ev.id, "10.0.0.11").id == a.id
    update_team(conn, b.id, name="БЛЕДНЫЕ", position=0)
    assert list_teams(conn, ev.id)[0].name == "БЛЕДНЫЕ"
    delete_team(conn, a.id)
    assert len(list_teams(conn, ev.id)) == 1
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** `id` — 8 символов `secrets.token_hex(4)`; `position` при создании — следующий по порядку. Возвращаемые объекты собираются из `sqlite3.Row` в dataclass.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: хранилище команд и олимпиады"`.

---

### Задача 4: Хранилище конкурсов и заданий

**Files:**
- Create: `app/store/content.py`, `tests/test_store_content.py`
- Modify: `app/domain/models.py`

**Interfaces:**
- Produces: `Contest(id, event_id, round_no, order_no, kind, title, work_seconds, contest_seconds, rubric, payload)`, `Task(id, contest_id, no, payload, answer)`; `create_contest(conn, event_id, round_no, order_no, kind, title, work_seconds=None, contest_seconds=None, rubric=None, payload=None) -> Contest`; `list_contests(conn, event_id) -> list[Contest]`; `update_contest(conn, contest_id, **fields) -> Contest`; `create_task(conn, contest_id, no, payload, answer) -> Task`; `list_tasks(conn, contest_id) -> list[Task]`; `update_task(conn, task_id, **fields) -> Task`; `delete_task(conn, task_id) -> None`.

Виды конкурсов (`kind`): `multi_choice3`, `free_text`, `single_choice`, `quiz_board`, `video_question`.

- [ ] **Шаг 1. Тест**

```python
def test_contest_and_task_roundtrip(conn, event):
    c = create_contest(conn, event.id, 1, 1, "multi_choice3", "Исправленному верить",
                       120, 420, rubric={"matrix": {"3,0": 3, "2,1": 2}})
    t = create_task(conn, c.id, 1,
                    payload={"statements": [{"id": "s1", "text": "A"}, {"id": "s2", "text": "B"}]},
                    answer={"correct": ["s1"]})
    again = list_tasks(conn, c.id)[0]
    assert again.payload["statements"][1]["text"] == "B"
    assert again.answer["correct"] == ["s1"]
    assert list_contests(conn, event.id)[0].rubric["matrix"]["2,1"] == 2
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** `rubric` и `payload`/`answer` — `json.dumps(..., ensure_ascii=False)` при записи и `json.loads` при чтении. `create_contest` не валидирует вид — это делает веб-слой.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: хранилище конкурсов и заданий"`.

---

### Задача 5: Начисление за конкурсы 1 и 3

**Files:**
- Create: `app/domain/scoring.py`, `tests/test_scoring.py`

**Interfaces:**
- Produces: `DEFAULT_MATRIX: dict[tuple[int, int], int]`, `score_multi_choice3(selected: Sequence[str], correct: Sequence[str], matrix: Mapping[tuple[int, int], int] = DEFAULT_MATRIX) -> int`, `score_single_choice(selected: str | None, correct: str, points: int = 4) -> int`.

`DEFAULT_MATRIX` — значения из спеки §8.3: `(3,0)=3`, `(2,1)=2`, `(1,2)=-1`, `(0,3)=-3`; остальные клетки — `correct - wrong`.

- [ ] **Шаг 1. Тест**

```python
@pytest.mark.parametrize("selected,expected", [
    (["a", "b", "c"], 3),          # 3 верных
    (["a", "b", "x"], 2),          # 2 верных + 1 неверный — таблица регламента
    (["a", "x", "y"], -1),         # 1 верный + 2 неверных
    (["x", "y", "z"], -3),         # 3 неверных
    ([], -3),                      # ничего не выбрано
    (["a"], 1),                    # частичный выбор
    (["a", "b"], 2),
])
def test_multi_choice3(selected, expected):
    assert score_multi_choice3(selected, ["a", "b", "c"]) == expected

def test_multi_choice3_rejects_four():
    with pytest.raises(ValueError):
        score_multi_choice3(["a", "b", "c", "d"], ["a", "b", "c"])

def test_single_choice():
    assert score_single_choice("i3", "i3") == 4
    assert score_single_choice("i1", "i3") == 0
    assert score_single_choice(None, "i3") == 0
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Считать `c = len(set(selected) & set(correct))`, `w = len(set(selected) - set(correct))`; при пустом `selected` вернуть `-3`; иначе `matrix.get((c, w), c - w)`.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: начисление баллов за конкурсы 1 и 3"`.

---

### Задача 6: Перевод очков в места и турнирная таблица

**Files:**
- Create: `app/domain/rank.py`, `app/domain/standings.py`, `tests/test_rank.py`, `tests/test_standings.py`

**Interfaces:**
- Produces: `DEFAULT_PLACE_POINTS: list[int]` = `[8, 7, 6, 5, 4, 3, 2, 1]`; `quiz_points(raw: Mapping[str, int], table: Sequence[int] = DEFAULT_PLACE_POINTS) -> dict[str, int]`; `Standing(team_id: str, place: int, total: int)`; `standings(team_ids: Sequence[str], totals: Mapping[str, int]) -> list[Standing]`.

- [ ] **Шаг 1. Тест**

```python
def test_places_eight_teams():
    raw = {f"t{i}": 100 - i for i in range(1, 9)}
    assert list(quiz_points(raw).values()) == [8, 7, 6, 5, 4, 3, 2, 1]

def test_four_teams_use_top_rows():
    raw = {"a": 40, "b": 30, "c": 20, "d": 10}
    assert quiz_points(raw) == {"a": 8, "b": 7, "c": 6, "d": 5}

def test_tie_shares_place_and_skips_next():
    raw = {"a": 50, "b": 40, "c": 40, "d": 10}
    assert quiz_points(raw) == {"a": 8, "b": 7, "c": 7, "d": 4}

def test_negative_gets_zero_and_no_row():
    raw = {"a": 50, "b": 40, "c": -10, "d": -20}
    assert quiz_points(raw) == {"a": 8, "b": 7, "c": 0, "d": 0}

def test_all_negative():
    assert quiz_points({"a": -1, "b": -2}) == {"a": 0, "b": 0}

def test_standings_sort_and_tie_break():
    result = standings(["t1", "t2", "t3"], {"t1": 10, "t2": 10, "t3": 4})
    assert [(s.team_id, s.place) for s in result] == [("t1", 1), ("t2", 2), ("t3", 3)]
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Отрицательные — в ноль и исключаются из нумерации мест. Группы с равными очками получают одно место и одни баллы; следующее место сдвигается на число участников группы. `standings` сортирует по `total` по убыванию, при равенстве — по порядку в `team_ids`.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: перевод очков в места и турнирная таблица"`.

---

### Задача 7: Таймеры и дедлайны

**Files:**
- Create: `app/domain/timer.py`, `tests/test_timer.py`

**Interfaces:**
- Produces: `deadline(started_at: float, seconds: int) -> float`; `remaining(deadline_ts: float | None, now: float) -> int`; `is_over(deadline_ts: float | None, now: float) -> bool`.

- [ ] **Шаг 1. Тест**

```python
def test_remaining_counts_down_and_clamps():
    assert remaining(1000.0, 970.0) == 30
    assert remaining(1000.0, 1000.5) == 0
    assert remaining(None, 5.0) == 0

def test_is_over():
    assert is_over(1000.0, 1001.0) is True
    assert is_over(1000.0, 999.0) is False
    assert is_over(None, 999.0) is False
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** `remaining` возвращает `max(0, int(round(deadline_ts - now)))`; `deadline` — `started_at + seconds`.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: таймеры и дедлайны"`.

---

### Задача 8: Состояние партии, попытки и финализация черновика

**Files:**
- Create: `app/domain/run.py`, `app/store/play.py`, `tests/test_play.py`

**Interfaces:**
- Consumes: `connect`, `list_teams`, `list_tasks`, `deadline`.
- Produces: `Run(id, event_id, state: dict, created_at, updated_at)`; `start_run(conn, event_id) -> Run`; `load_run(conn, run_id) -> Run`; `save_run(conn, run) -> None`; `open_contest(conn, run, contest, team_ids, now) -> Run` (случайное назначение заданий, фаза `work`, дедлайн); `close_contest(conn, run, now) -> Run` (фаза `collect`, финализация всех черновиков); `pause(conn, run, now)`, `resume(conn, run, now)`, `extend(conn, run, seconds, team_id=None, now=...)`; `team_deadline(run, team_id) -> float | None`; `save_draft(conn, run, contest_id, team_id, task_id, answer, now) -> None`; `submit(conn, run, contest_id, team_id, task_id, answer, now) -> bool`; `attempt_for(conn, run_id, contest_id, team_id) -> dict | None`.

Состояние партии (`runs.state`, JSON): `contest_id`, `phase` (`idle|rules|work|collect|review|results|round_results|final`), `work_deadline`, `contest_deadline`, `paused_remaining`, `extensions` (`{team_id: seconds}`), `slides_started_at`, `voice`, `video`, `quiz`.

- [ ] **Шаг 1. Тест**

```python
def test_open_assigns_and_close_keeps_draft(conn, event, teams, contest_c1):
    run = start_run(conn, event.id)
    run = open_contest(conn, run, contest_c1, [t.id for t in teams], now=1000.0)
    assert run.state["phase"] == "work"
    assert run.state["work_deadline"] == 1120.0
    assignment = attempt_for(conn, run.id, contest_c1.id, teams[0].id)
    assert assignment["task_id"] in {t.id for t in list_tasks(conn, contest_c1.id)}
    save_draft(conn, run, contest_c1.id, teams[0].id, assignment["task_id"],
               {"selected": ["a", "b"]}, now=1050.0)
    run = close_contest(conn, run, now=1121.0)
    kept = attempt_for(conn, run.id, contest_c1.id, teams[0].id)
    assert kept["submitted"] is True
    assert kept["answer"] == {"selected": ["a", "b"]}

def test_late_submit_rejected(conn, event, teams, contest_c1):
    run = start_run(conn, event.id)
    run = open_contest(conn, run, contest_c1, [t.id for t in teams], now=1000.0)
    task_id = attempt_for(conn, run.id, contest_c1.id, teams[0].id)["task_id"]
    assert submit(conn, run, contest_c1.id, teams[0].id, task_id, {"selected": []}, 1200.0) is False

def test_extension_keeps_one_team_open(conn, event, teams, contest_c1):
    run = start_run(conn, event.id)
    run = open_contest(conn, run, contest_c1, [t.id for t in teams], now=1000.0)
    run = extend(conn, run, 60, team_id=teams[0].id, now=1100.0)
    assert team_deadline(run, teams[0].id) == 1180.0
    assert team_deadline(run, teams[1].id) == 1120.0

def test_run_survives_restart(conn, event, teams, contest_c1):
    run = start_run(conn, event.id)
    run = open_contest(conn, run, contest_c1, [t.id for t in teams], now=1000.0)
    save_run(conn, run)
    again = load_run(conn, run.id)
    assert again.state["phase"] == "work" and again.state["work_deadline"] == 1120.0
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Назначение — `random.sample` по числу команд; если заданий меньше, раздавать по кругу после перемешивания. `close_contest` ставит `submitted=1` всем попыткам конкурса. `submit` возвращает `False`, если `now > team_deadline`. `save_draft` не перезаписывает уже отправленный ответ.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: состояние партии, попытки и финализация черновика"`.

---

### Задача 9: SSE-хаб и снимки состояния

**Files:**
- Create: `app/web/__init__.py`, `app/web/hub.py`, `app/web/views.py`, `tests/test_hub.py`, `tests/test_views.py`

**Interfaces:**
- Produces: `Hub.subscribe(role: str) -> asyncio.Queue[dict]`, `Hub.unsubscribe(role: str, q)`, `Hub.publish(role: str, payload: dict) -> None`; `Hub.stream(role: str) -> AsyncIterator[str]` (формат `data: <json>\n\n`, heartbeat каждые 15 с); `snapshot(conn, run, role: str, team_id: str | None = None, now: float | None = None) -> dict`; `totals(conn, run) -> dict[str, int]`.

Роли хаба: `"screen"`, `"master"`, `"team:<id>"`. Снимок содержит: `server_now`, `phase`, `contest`, `teams` (id, name, color, total), `work_remaining`, `contest_remaining`, `slides`, `voice`, `board`, а для роли `team` — `my` (свой ответ, свой дедлайн, своё задание). `totals` суммирует `override`, если он есть, иначе `computed` по всем конкурсам партии.

- [ ] **Шаг 1. Тест**

```python
async def test_publish_reaches_subscriber():
    hub = Hub()
    q = hub.subscribe("screen")
    hub.publish("screen", {"phase": "work"})
    assert await asyncio.wait_for(q.get(), timeout=1) == {"phase": "work"}

def test_team_view_hides_other_answers(conn, run, two_attempts):
    snap = snapshot(conn, run, "team", team_id="t1", now=1050.0)
    assert set(snap["my"]) == {"team_id", "answer", "deadline", "task", "submitted"}
    assert "attempts" not in snap
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Хаб держит `dict[str, set[Queue]]` под `asyncio.Lock`. `publish` кладёт копию словаря в каждую очередь. `snapshot` собирает данные из `load_run`, `list_teams`, `get_scores`; для роли `team` добавляет `my` и убирает чужие попытки.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: SSE-хаб и снимки состояния"`.

---

### Задача 10: Доступ к пульту по PIN

**Files:**
- Create: `app/web/auth.py`, `app/templates/master/login.html`, `tests/test_auth.py`
- Modify: `app/main.py`

**Interfaces:**
- Consumes: `Settings.pin`.
- Produces: `master_cookie(settings: Settings) -> str`, `is_master(request: Request, settings: Settings) -> bool`, зависимость `require_master`.

- [ ] **Шаг 1. Тест**

```python
async def test_master_requires_pin(client):
    r = await client.get("/master", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/master/login"

async def test_wrong_pin_rejected(client):
    r = await client.post("/master/login", data={"pin": "nope"})
    assert r.status_code == 403

async def test_right_pin_grants_access(client):
    r = await client.post("/master/login", data={"pin": "2468"}, follow_redirects=False)
    assert r.status_code == 303
    assert (await client.get("/master")).status_code == 200
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Cookie `olympiad_master` = `hmac_sha256(pin, b"master")`, `httponly`, `samesite=lax`. `GET /master/login` — форма, `POST /master/login` сверяет PIN; `GET /master` — заглушка «пульт». В `tests/conftest.py` — фикстура `master_client`: отдельный `AsyncClient` с уже установленной cookie мастера.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: доступ к пульту по PIN"`.

---

### Задача 11: Экран команды для конкурса 1

**Files:**
- Create: `app/web/routes_team.py`, `app/templates/team/base.html`, `app/templates/team/task_multi.html`, `app/templates/team/wait.html`, `app/static/team.js`, `app/static/app.css`, `tests/test_team_c1.py`
- Modify: `app/main.py`

**Interfaces:**
- Consumes: `team_by_code`, `team_by_ip`, `load_run`, `attempt_for`, `save_draft`, `submit`, `snapshot`.
- Produces: `GET /team/{code}` (HTML), `GET /team` (команда по IP машины), `POST /team/{code}/answer` (JSON `{"selected": [...]}`), `POST /team/{code}/finish`, `GET /team/{code}/events` (SSE).

- [ ] **Шаг 1. Тест**

```python
async def test_c1_flow(client, seeded_c1):
    page = await client.get("/team/t1")
    assert page.status_code == 200 and "Исправленному верить" in page.text
    r = await client.post("/team/t1/answer", json={"selected": ["a", "b", "c"]})
    assert r.status_code == 200
    r = await client.post("/team/t1/finish")
    assert r.status_code == 200
    assert attempt_for(conn, run_id, contest_id, "t1")["submitted"] is True

async def test_c1_rejects_four_selected(client, seeded_c1):
    r = await client.post("/team/t1/answer", json={"selected": ["a", "b", "c", "d"]})
    assert r.status_code == 400

async def test_bare_team_url_resolves_by_ip(client, seeded_c1_bound_ip):
    page = await client.get("/team", headers={"x-forwarded-for": "10.0.0.11"})
    assert page.status_code == 200 and "КОСМОСТАРZ" in page.text
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Страница рендерит портрет, справку и 10 утверждений с чекбоксами; счётчик «выбрано 2 из 3». JS отправляет черновик по изменению (не чаще раза в секунду) и блокирует четвёртый чекбокс. Сервер отвечает `409`, если дедлайн команды прошёл, и `400` при более трёх выбранных. После `finish` — экран «ответ принят».

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: экран команды для конкурса 1"`.

---

### Задача 12: Экран команды для конкурсов 2 и 3, состояния и перезагрузка

**Files:**
- Modify: `app/web/routes_team.py`, `app/templates/team/`, `app/static/team.js`
- Create: `app/templates/team/task_text.html`, `app/templates/team/task_single.html`, `app/templates/team/done.html`, `tests/test_team_text.py`

**Interfaces:**
- Produces: `POST /team/{code}/answer` принимает и `{"text": "..."}`, и `{"selected": "i3"}` в зависимости от вида конкурса.

- [ ] **Шаг 1. Тест**

```python
async def test_text_draft_survives_reload(client, seeded_c2):
    await client.post("/team/t1/answer", json={"text": "кетоацидоз"})
    page = await client.get("/team/t1")
    assert "кетоацидоз" in page.text            # черновик вернулся в поле

async def test_text_after_deadline_is_409(client, seeded_c2_expired):
    r = await client.post("/team/t1/answer", json={"text": "поздно"})
    assert r.status_code == 409
    assert attempt_for(conn, run_id, contest_id, "t1")["answer"]["text"] == "кетоацидоз"

async def test_single_choice(client, seeded_c3):
    await client.post("/team/t1/answer", json={"selected": "i3"})
    assert attempt_for(conn, run_id, contest_id, "t1")["answer"] == {"selected": "i3"}
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Общий обработчик определяет вид конкурса по `contest.kind` и валидирует полезную нагрузку. Текст сохраняется с задержкой 1,5 с после последнего нажатия. Страница заполняется из сохранённого черновика. После закрытия — экран «время вышло, ответ сохранён».

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: экран команды для конкурсов 2 и 3"`.

---

### Задача 13: Пульт — управление конкурсом

**Files:**
- Create: `app/web/routes_master.py`, `app/templates/master/console.html`, `app/templates/master/base.html`, `app/static/master.js`, `tests/test_master_control.py`
- Modify: `app/main.py`

**Interfaces:**
- Consumes: `start_run`, `open_contest`, `close_contest`, `pause`, `resume`, `extend`, `Hub.publish`.
- Produces: `GET /master` (пульт), `POST /master/contest/{contest_id}/open`, `/close`, `/pause`, `/resume`, `/extend` (поле `seconds`, необязательное `team_id`), `GET /master/events` (SSE).

- [ ] **Шаг 1. Тест**

```python
async def test_open_starts_work_and_close_stops(master_client, seeded_event):
    r = await master_client.post(f"/master/contest/{c1.id}/open", follow_redirects=False)
    assert r.status_code == 303
    snap = snapshot(conn, load_run(conn, run_id), "screen")
    assert snap["phase"] == "work" and 118 <= snap["work_remaining"] <= 120
    await master_client.post(f"/master/contest/{c1.id}/close", follow_redirects=False)
    assert snapshot(conn, load_run(conn, run_id), "screen")["phase"] == "collect"

async def test_extend_one_team(master_client, seeded_open):
    await master_client.post(f"/master/contest/{c1.id}/extend",
                             data={"seconds": "60", "team_id": "t1"}, follow_redirects=False)
    assert team_deadline(load_run(conn, run_id), "t1") == 1180.0
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Пульт показывает список конкурсов, фазу, остатки времени и кнопки. Каждое действие сохраняет состояние, пишет audit и публикует снимки в хаб для `screen`, `master`, `team:*`. `extend` без `team_id` продлевает конкурс целиком.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: пульт управления конкурсом"`.

---

### Задача 14: Пульт — разбор ответов, автобаллы и правка с причиной

**Files:**
- Create: `app/templates/master/review.html`, `tests/test_grading.py`
- Modify: `app/web/routes_master.py`, `app/store/play.py`

**Interfaces:**
- Consumes: `list_attempts`, `score_multi_choice3`, `score_single_choice`, `set_score`, `audit`.
- Produces: `compute_scores(conn, run, contest) -> dict[str, int]` (вызывается при `close`), `manual_points(contest, value: int) -> int` (проверяет значение по `contest.rubric["allowed"]`), `POST /master/score/{contest_id}/{team_id}` с полями `value`, `reason`; `GET /master/contest/{contest_id}/review`.

- [ ] **Шаг 1. Тест**

```python
async def test_c1_autoscore_and_override(master_client, seeded_c1_answered):
    await master_client.post(f"/master/contest/{c1.id}/close", follow_redirects=False)
    assert score_of(conn, run_id, c1.id, "t1")["computed"] == 3
    await master_client.post(f"/master/score/{c1.id}/t1",
                             data={"value": "1", "reason": "техническая неисправность"},
                             follow_redirects=False)
    row = score_of(conn, run_id, c1.id, "t1")
    assert (row["computed"], row["override"], row["reason"]) == (3, 1, "техническая неисправность")
    assert audit_last(conn)["kind"] == "score_override"

def test_manual_rubric_values(conn, run, c2):
    assert manual_points(c2, 6) == 6 and manual_points(c2, 3) == 3 and manual_points(c2, 0) == 0
    with pytest.raises(ValueError):
        manual_points(c2, 5)
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** `close` для `multi_choice3` и `single_choice` считает баллы из попыток и матрицы конкурса (`rubric["matrix"]`, ключи `"c,w"` переводятся в пары целых), для остальных оставляет 0 до ручной оценки. Страница разбора показывает ответ команды, верный ответ и кнопки рубрики (6/3/0 или 5/4/3/2/1/0) плюс поле произвольного числа. Правка пишет `override`, `reason`, `audit`.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: разбор ответов, автобаллы и правка с причиной"`.

---

### Задача 15: Экран проектора — сцены, слайдшоу, таймер

**Files:**
- Create: `app/web/routes_screen.py`, `app/templates/screen/base.html`, `app/templates/screen/rules.html`, `app/templates/screen/slides.html`, `app/templates/screen/results.html`, `app/static/screen.js`, `app/static/screen.css`, `tests/test_screen.py`
- Modify: `app/main.py`, `app/web/views.py`

**Interfaces:**
- Produces: `GET /screen` (HTML), `GET /screen/events` (SSE); в снимке для `screen` — `slides_index` и `slides_count`, посчитанные из `slides_started_at` и `server_now`.

- [ ] **Шаг 1. Тест**

```python
def test_slide_index_follows_server_clock(conn, run_with_slides):
    first = snapshot(conn, run_with_slides, "screen", now=1000.0)
    second = snapshot(conn, run_with_slides, "screen", now=1025.0)
    assert (first["slides_index"], second["slides_index"]) == (0, 3)

def test_slide_index_holds_last_when_over(conn, run_with_slides):
    snap = snapshot(conn, run_with_slides, "screen", now=9999.0)
    assert snap["slides_index"] == snap["slides_count"] - 1
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Сцены: заставка, правила, слайдшоу с таймером, результаты конкурса, итоги раунда, финал. JS получает снимок по SSE, подставляет текст и остаток времени, считая его от `server_now` и дедлайна; слайд вычисляется из снимка. Перезагрузка страницы даёт ту же сцену. Шрифты и портреты переносятся из прежнего репозитория (`web/public/fonts`, `assets/portraits`) в `app/static/fonts` и `media/portraits`; внешних шрифтов нет.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: экран проектора со сценами и слайдшоу"`.

---

### Задача 16: Автомат «Свояка»

**Files:**
- Create: `app/domain/quiz.py`, `tests/test_quiz.py`

**Interfaces:**
- Produces: `QuizState(questions: dict[str, str], chooser: str, fallback_chooser: str, current: str | None, phase: str, think_deadline: float | None, steal_deadline: float | None, excluded: list[str], buzz: str | None, open_count: int)`; `start_quiz(questions, first_chooser, fallback_chooser, now) -> QuizState`; `select_question(q, task_id, team_id, value, now) -> QuizState`; `judge(q, team_id, correct, value, now) -> tuple[QuizState, dict]`; `buzz(q, team_id, now) -> QuizState`; `tick(q, now) -> QuizState`.

Фазы: `select`, `think`, `steal`, `answering`, `finished`. Время на размышление: 10 и 20 → 10 с, 30 → 15 с, 40 и 50 → 20 с. Бюджет перехвата — 30 с.

- [ ] **Шаг 1. Тест**

```python
def test_think_time_by_value():
    q = start_quiz({"q1": "open"}, "t1", "t8", now=0.0)
    assert select_question(q, "q1", "t1", 30, now=10.0).think_deadline == 25.0

def test_correct_keeps_chooser_and_closes_question():
    q = _in_think("t1", value=10, now=0.0)
    q, out = judge(q, "t1", True, 10, now=5.0)
    assert q.phase == "select" and q.chooser == "t1" and q.questions["q1"] == "closed"
    assert out == {"award": ("t1", 10), "penalty": None}

def test_wrong_opens_steal_budget():
    q, out = judge(_in_think("t1", value=20, now=0.0), "t1", False, 20, now=5.0)
    assert q.phase == "steal" and q.steal_deadline == 35.0 and q.excluded == ["t1"]
    assert out == {"award": None, "penalty": ("t1", 20)}

def test_first_buzz_wins_and_duplicate_ignored():
    q = _in_steal()
    q = buzz(q, "t2", now=11.0)
    q = buzz(q, "t3", now=11.1)
    assert q.buzz == "t2" and q.phase == "answering"

def test_wrong_stealer_excluded_and_chain_continues():
    q = judge(_in_steal(), "t2", False, 20, now=12.0)[0]
    assert q.phase == "steal" and "t2" in q.excluded and q.buzz is None
    assert q.steal_deadline == 30.0

def test_budget_expiry_moves_to_fallback_chooser():
    q = tick(_in_steal(), now=41.0)
    assert q.phase == "select" and q.chooser == "t8" and q.questions["q1"] == "closed"

def test_last_question_finishes():
    q = start_quiz({"q1": "open"}, "t1", "t8", now=0.0)
    q = select_question(q, "q1", "t1", 10, now=0.0)
    q = judge(q, "t1", True, 10, now=1.0)[0]
    assert q.phase == "finished"
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** `judge` возвращает начисление или штраф, но баллы не трогает — их применяет маршрут. `tick` переводит `think` в `steal` по истечении времени (владеющая команда исключается и штрафуется), `steal` — в `select` с `fallback_chooser`. `buzz` игнорируется вне `steal` и для исключённых.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: автомат конкурса Свояк"`.

---

### Задача 17: «Свояк» на пульте, ноутбуках и проекторе

**Files:**
- Create: `app/templates/team/quiz.html`, `app/templates/master/quiz.html`, `app/templates/screen/quiz.html`, `tests/test_quiz_flow.py`
- Modify: `app/web/routes_team.py`, `app/web/routes_master.py`, `app/static/team.js`, `app/static/screen.js`

**Interfaces:**
- Produces: `POST /team/{code}/quiz/select` (`{"task_id": "..."}`), `POST /team/{code}/buzz`, `POST /master/quiz/judge` (`{"team_id": "...", "correct": "1|0"}`); в снимке — `board` с `categories`, `values`, `state` и открытым вопросом только в фазе `answering` или после закрытия.

- [ ] **Шаг 1. Тест**

```python
async def test_full_question_cycle(client, master_client, seeded_quiz):
    await client.post("/team/t1/quiz/select", json={"task_id": "q30"})
    assert snapshot(conn, run, "screen")["board"]["current"]["text"].startswith("Вопрос")
    await master_client.post("/master/quiz/judge", data={"team_id": "t1", "correct": "0"})
    await client.post("/team/t2/buzz")
    await client.post("/team/t3/buzz")
    assert snapshot(conn, run, "master")["board"]["buzz"] == "t2"
    await master_client.post("/master/quiz/judge", data={"team_id": "t2", "correct": "1"})
    scores = totals(conn, run)
    assert scores["t2"] == 30 and scores["t1"] == -30

async def test_buzz_outside_steal_ignored(client, seeded_quiz):
    r = await client.post("/team/t2/buzz")
    assert r.status_code == 409
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Ноутбук в фазе `select` показывает поле 5×5, выбор доступен только `chooser`; в фазе `steal` — большая кнопка «пробел». Пульт показывает текущий вопрос, ответ и две кнопки «верно/неверно». Проектор показывает выбранный вопрос всем. Баллы пишутся в `scores` как ручные (`computed` = накопленные очки, `override` не нужен) с записью в audit.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: Свояк на пульте, ноутбуках и проекторе"`.

---

### Задача 18: Конкурс 5 — видео и одновременный ответ

**Files:**
- Create: `app/templates/team/video_answer.html`, `app/templates/master/video.html`, `app/templates/screen/video.html`, `tests/test_video.py`
- Modify: `app/web/routes_master.py`, `app/web/routes_team.py`, `app/web/views.py`

**Interfaces:**
- Produces: `POST /master/video/next` (следующее видео в очереди), `POST /master/video/open_answers` (открывает ввод на 180 с), `POST /master/video/reveal` (показ верного ответа). Очередь — команды по убыванию суммы после раунда 2.

- [ ] **Шаг 1. Тест**

```python
async def test_answers_open_simultaneously_for_180s(master_client, seeded_video):
    await master_client.post("/master/video/open_answers", follow_redirects=False)
    snap = snapshot(conn, run, "team", team_id="t1", now=2000.0)
    assert snap["my"]["deadline"] == 2180.0
    r = await client.post("/team/t1/answer", json={"text": "декомпрессионная болезнь"})
    assert r.status_code == 200
    r = await client.post("/team/t8/answer", json={"text": "тепловой удар"})
    assert r.status_code == 200

async def test_video_queue_starts_with_leader(master_client, seeded_video):
    await master_client.post("/master/video/next", follow_redirects=False)
    assert snapshot(conn, run, "screen")["board"]["video"]["team_id"] == "t5"
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** `board.video` = `{"team_id", "src", "index"}`. Проектор играет файл. Ведущий жмёт «следующее» и «открыть ответ»; окно ответа общее и фиксируется по стенным часам. После закрытия — сцена с верным ответом и разбор по рубрике 5–0.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: конкурс 5 с видео и одновременным ответом"`.

---

### Задача 19: Редактирование команд и конкурсов в пульте

**Files:**
- Create: `app/templates/master/teams.html`, `app/templates/master/contests.html`, `tests/test_edit_teams_contests.py`
- Modify: `app/web/routes_master.py`

**Interfaces:**
- Produces: `GET/POST /master/teams`, `POST /master/teams/{team_id}` (переименование, цвет, IP), `POST /master/teams/{team_id}/delete`, `POST /master/teams/reorder`; `GET/POST /master/contests`, `POST /master/contests/{contest_id}` (название, времена, рубрика), `POST /master/contests/{contest_id}/delete`.

- [ ] **Шаг 1. Тест**

```python
async def test_create_and_reorder_teams(master_client, seeded_event):
    await master_client.post("/master/teams", data={"name": "НОВАЯ", "faculty": "1 факультет"},
                             follow_redirects=False)
    assert list_teams(conn, event_id)[-1].name == "НОВАЯ"
    await master_client.post("/master/teams/reorder", data={"order": "t2,t1"}, follow_redirects=False)
    assert [t.id for t in list_teams(conn, event_id)][:2] == ["t2", "t1"]

async def test_edit_contest_timings(master_client, seeded_event):
    await master_client.post(f"/master/contests/{c1.id}",
                             data={"title": "Исправленному верить", "work_seconds": "150",
                                   "contest_seconds": "420"}, follow_redirects=False)
    assert list_contests(conn, event_id)[0].work_seconds == 150
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Формы серверные, после сохранения redirect на список. Рубрика редактируется как JSON в textarea с проверкой разбора и сообщением об ошибке. Удаление команды запрещено, если партия уже начата.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: редактирование команд и конкурсов"`.

---

### Задача 20: Редактирование заданий и загрузка медиа

**Files:**
- Create: `app/templates/master/tasks.html`, `app/web/media.py`, `tests/test_edit_tasks.py`
- Modify: `app/web/routes_master.py`

**Interfaces:**
- Produces: `POST /master/media` (`multipart`, возвращает `{"path": "/media/<name>"}`), `GET/POST /master/contests/{contest_id}/tasks`, `POST /master/tasks/{task_id}`, `POST /master/tasks/{task_id}/delete`.

- [ ] **Шаг 1. Тест**

```python
async def test_upload_png_and_reference_from_task(master_client, seeded_c1):
    files = {"file": ("portrait.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png")}
    r = await master_client.post("/master/media", files=files)
    assert r.status_code == 200 and r.json()["path"].startswith("/media/")
    path = r.json()["path"]
    await master_client.post(f"/master/tasks/{task_id}",
                             data={"payload": json.dumps({"portrait": path, "statements": []}),
                                   "answer": json.dumps({"correct": []})}, follow_redirects=False)
    assert list_tasks(conn, c1.id)[0].payload["portrait"] == path

async def test_upload_rejects_html(master_client):
    files = {"file": ("x.html", b"<script>", "text/html")}
    assert (await master_client.post("/master/media", files=files)).status_code == 400
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Разрешены `image/*` и `video/*`, до 200 МБ; имя файла — `secrets.token_hex(8)` плюс исходное расширение; запись в `settings.media_dir`, отдача по `/media`. Задания редактируются как JSON payload/answer с валидацией по виду конкурса.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: редактирование заданий и загрузка медиа"`.

---

### Задача 21: Голос ведущего

**Files:**
- Create: `app/templates/master/voice.html`, `app/static/screen.js` (дополнение), `tests/test_voice.py`
- Modify: `app/web/routes_master.py`, `app/web/views.py`, `app/templates/screen/`

**Interfaces:**
- Produces: `POST /master/voice/play` (`{"line_id": "rules"}`), `POST /master/voice/stop`; в снимке — `voice = {"line_id", "src", "started_at"}`; реплики конкурса хранятся в `contest.payload["voice"]` как `[{"id", "text", "src"}]`.

- [ ] **Шаг 1. Тест**

```python
async def test_play_and_stop_voice(master_client, seeded_c1_with_voice):
    await master_client.post("/master/voice/play", data={"line_id": "rules"}, follow_redirects=False)
    snap = snapshot(conn, run, "screen", now=100.0)
    assert snap["voice"]["line_id"] == "rules" and snap["voice"]["src"].endswith(".mp3")
    await master_client.post("/master/voice/stop", follow_redirects=False)
    assert snapshot(conn, run, "screen", now=101.0)["voice"] is None
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** Проигрывание ставит `voice` в состояние партии и рассылает снимок; остановка очищает. Экран играет `src` после разблокировки звука (клик при подготовке) и показывает индикатор «звук разблокирован». Текст реплики дублируется на экране.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: голос ведущего"`.

---

### Задача 22: Фиксация итогов, пересчёт и выгрузка

**Files:**
- Create: `app/web/routes_results.py`, `app/domain/export.py`, `tests/test_results.py`
- Modify: `app/web/routes_master.py`, `app/templates/master/`

**Interfaces:**
- Consumes: `totals` (задача 9), `set_score`, `audit`.
- Produces: `POST /master/contest/{contest_id}/confirm` (фиксирует итоги), `POST /master/contest/{contest_id}/recalc` (пересчитывает и пишет audit), `GET /master/results.csv`; `results_rows(conn, run) -> list[dict]`.

- [ ] **Шаг 1. Тест**

```python
async def test_freeze_blocks_recompute_until_recalc(master_client, seeded_c1_answered):
    await master_client.post(f"/master/contest/{c1.id}/confirm", follow_redirects=False)
    update_task(conn, task_id, answer={"correct": ["x", "y", "z"]})
    await master_client.post(f"/master/contest/{c1.id}/close", follow_redirects=False)
    assert score_of(conn, run_id, c1.id, "t1")["computed"] == 3   # не изменился
    await master_client.post(f"/master/contest/{c1.id}/recalc", follow_redirects=False)
    assert score_of(conn, run_id, c1.id, "t1")["computed"] == 0

async def test_csv_has_row_per_team_and_contest(master_client, seeded_full):
    body = (await master_client.get("/master/results.csv")).text
    assert body.splitlines()[0] == "team,contest,points"
    assert len(body.splitlines()) == 1 + 8 * 5

async def test_final_scene_names_the_winner(master_client, seeded_full):
    snap = snapshot(conn, run, "screen")
    assert snap["board"]["standings"][0]["team_id"] == "t5"
    assert snap["board"]["winner"] == "t5"
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** `frozen` заполняется при `confirm`; повторный `close` не пересчитывает зафиксированные конкурсы. `recalc` снимает фиксацию, пересчитывает и снова фиксирует, оставляя запись в audit. CSV — `team,contest,points`, UTF-8 с BOM.

- [ ] **Шаг 4. Прогон** — PASS.

- [ ] **Шаг 5. Коммит** — `git commit -m "feat: фиксация итогов, пересчёт и выгрузка"`.

---

### Задача 23: Развёртывание, демо-контент и прогон

**Files:**
- Create: `scripts/__init__.py`, `scripts/seed_demo.py`, `scripts/run.sh`, `README.md`, `docs/runbook.md`, `tests/test_seed.py`

**Interfaces:**
- Produces: `python -m scripts.seed_demo --db data/olympiad.sqlite3` — олимпиада с 8 командами, 5 конкурсами всех видов и коротким контентом; `scripts/run.sh` — `uv run uvicorn app.main:app --host 0.0.0.0 --port 8000`.

- [ ] **Шаг 1. Тест**

```python
def test_seed_creates_full_event(tmp_path):
    path = tmp_path / "db.sqlite3"; init_db(path); conn = connect(path)
    event_id = seed_demo(conn)
    assert len(list_teams(conn, event_id)) == 8
    assert [c.kind for c in list_contests(conn, event_id)] == [
        "multi_choice3", "free_text", "single_choice", "quiz_board", "video_question"]
    assert all(list_tasks(conn, c.id) for c in list_contests(conn, event_id))
```

- [ ] **Шаг 2. Прогон** — FAIL.

- [ ] **Шаг 3. Реализация.** `seed_demo` идемпотентен (повторный вызов не дублирует). `runbook.md`: адреса master/screen/team, PIN, копия базы перед вечером, разблокировка звука, порядок прогона, что делать при отказе ноутбука (продление одной команде и правка балла с причиной). `README.md`: установка через `uv sync`, запуск, тесты.

- [ ] **Шаг 4. Прогон** — `uv run pytest -q` и `uv run ruff check .`, оба зелёные.

- [ ] **Шаг 5. Коммит** — `git commit -m "chore: развёртывание, демо-контент и прогон"`.
