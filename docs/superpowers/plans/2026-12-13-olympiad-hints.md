# План: подсказки в «Где логика?»

> **Для агентов-исполнителей:** ОБЯЗАТЕЛЬНЫЙ ПОД-НАВЫК: используйте
> superpowers:subagent-driven-development (рекомендуется) или
> superpowers:executing-plans, чтобы выполнять план задачу за задачей. Шаги
> отмечаются чекбоксами (`- [ ]`).

**Goal:** Дать командам в «Где логика?» до трёх подсказок по кнопке под
картинкой со штрафом −1 балл из счёта конкурса за каждую взятую.

**Architecture:** Подсказки — новый необязательный список строк в
`task.payload.hints`; взятые индексы лежат в `attempts.answer.hints` и
объединяются при записи с текстом ответа. Штраф не хранится в `scores`, а
вычисляется из ответа одним помощником `hint_count` в трёх местах чтения
баллов: таблица баллов, CSV, разбор. Схема БД не меняется.

**Tech Stack:** Python 3.9, FastAPI, Jinja2, голый CSS, pytest, httpx, ruff.

**Spec:** `docs/superpowers/specs/2026-12-13-olympiad-hints-design.md`

## Global Constraints

- Python 3.9: без `match` и новых синтаксисов.
- Схема БД не меняется; новых таблиц и колонок нет.
- Формы пульта сливают `payload`/`answer` с существующими: неизвестные ключи
  сохраняются. Пустые подсказки не пишутся в `payload` вовсе, чтобы не менять
  сохранённые задания.
- Сервер авторитетен: все проверки взятия подсказки на сервере.
- Слияние «прочитать ответ — записать объединение» идёт одним синхронным
  участком обработчика без `await` между чтением и записью.
- Командам счёт не показывается; на кнопке только цена «−1 балл».
- Тесты: `uv run pytest -q`. Линтер: `uv run ruff check .`, длина строки 100.
- Коммит — только после паузы на просмотр диффа и команды пользователя;
  отдельным коммитом только файлы задачи, с `--no-gpg-sign`.

## Review Focus

1. Задание с подсказками, но без картинок — подсказки видны отдельным рядом
   после (пустого) ряда картинок, а не исчезают.
2. Картинок больше, чем подсказок — под «лишними» картинками нет кнопок,
   страница не ломается.
3. Автосохранение текста после взятой подсказки не обнуляет штраф.
4. Повторное нажатие и два ноутбука команды — один индекс, один штраф.
5. Конкурс без подсказок и команда без подсказок — подсчёт и разбор как
   раньше.

---

### Task 1: Подсказки в данных задания и форме пульта

**Files:**
- Modify: `app/web/config_forms.py:148-157`
- Modify: `app/web/routes_config.py:229-231`
- Modify: `app/templates/master/tasks.html:53-66` (форма правки) и
  `app/templates/master/tasks.html:184-196` (форма создания)
- Test: `tests/test_edit_tasks.py` (три теста)

**Interfaces:**
- Consumes: форма задания `free_text` (`prompt`, `images`, `reference`).
- Produces: `task.payload["hints"]` — список непустых строк, не длиннее трёх,
  в порядке картинок; ключа нет, если подсказок не ввели. Задачи 2 и 3 читают
  этот ключ.

- [ ] **Step 1: Записать падающие тесты**

В `tests/test_edit_tasks.py` добавить в начало импорты:

```python
import pytest
from fastapi import HTTPException

from app.store.content import get_task, list_tasks, update_task
from app.web.routes_config import _validate_task
```

и в конец файла тесты:

```python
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
        data={"no": str(task.no), "prompt": "Где логика?", "images": "", "hints": "", "reference": "ответ"},
        follow_redirects=False,
    )
    assert "hints" not in get_task(conn, task.id).payload


def test_free_text_hints_validation_limits_three():
    with pytest.raises(HTTPException):
        _validate_task("free_text", {"hints": ["a", "b", "c", "d"]}, {"reference": "x"})
```

- [ ] **Step 2: Прогнать тесты и убедиться, что они падают**

Run: `uv run pytest tests/test_edit_tasks.py -q`
Expected: FAIL — подсказки не сохраняются, `KeyError`/`IndexError` на
`payload["hints"]`, `_validate_task` не отклоняет четыре подсказки.

- [ ] **Step 3: Собирать `hints` в `build_task`**

В `app/web/config_forms.py`, ветка `free_text` (строки 148–157), после
`payload["images"] = _lines(form.get("images"))` добавить:

```python
        hints = _lines(form.get("hints"))[:3]
        if hints:
            payload["hints"] = hints
        else:
            payload.pop("hints", None)
```

- [ ] **Step 4: Проверить `hints` в `_validate_task`**

В `app/web/routes_config.py`, ветка `free_text` (строки 229–231), после проверки
эталона добавить:

```python
        hints = payload.get("hints")
        if hints is not None and (
            not isinstance(hints, list)
            or len(hints) > 3
            or not all(isinstance(hint, str) for hint in hints)
        ):
            raise HTTPException(status_code=400, detail="подсказки — до трёх строк")
```

- [ ] **Step 5: Добавить поле в обе формы `master/tasks.html`**

В ветке `free_text` формы правки (строки 53–66) после блока с картинками:

```html
          <label class="col-12">Подсказки, по строке (до трёх)
            <textarea class="form-control" name="hints" rows="3">{{ (task.payload.hints or []) | join('\n') }}</textarea>
          </label>
```

В ветке `free_text` формы создания (строки 184–196) после блока с картинками:

```html
      <label class="col-12">Подсказки, по строке (до трёх)
        <textarea class="form-control" name="hints" rows="3"></textarea>
      </label>
```

- [ ] **Step 6: Прогнать тесты**

Run: `uv run pytest tests/test_edit_tasks.py -q`
Expected: PASS, включая существующий `test_free_text_from_form` — он не должен
увидеть ключ `hints`.

- [ ] **Step 7: Полный набор и линтер**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты зелёные, ruff без замечаний.

- [ ] **Step 8: Остановиться на просмотр диффа**

Показать `git status --short`, `git diff --stat` и `git diff` по файлам задачи,
коммит не делать — ждать команды пользователя.

- [ ] **Step 9: Закоммитить по команде пользователя**

```bash
git add app/web/config_forms.py app/web/routes_config.py app/templates/master/tasks.html tests/test_edit_tasks.py
git commit --no-gpg-sign -m "feat: подсказки в задании «Где логика?»"
```

---

### Task 2: Кнопки подсказок, взятие и сохранение ответа

**Files:**
- Modify: `app/templates/team/task_text.html`
- Modify: `app/static/team.js`
- Modify: `app/static/app.css:158-159` (рядом с `.task-images`/`.task-image`)
- Modify: `app/web/routes_team.py` (ветка `free_text` в `_page`; `team_answer`;
  новый маршрут после `team_answer`)
- Modify: `app/web/views.py:191-196` (вырезание `hints` из team-снимка)
- Test: `tests/test_hints.py` (новый файл, восемь тестов)

**Interfaces:**
- Consumes: `task.payload["hints"]` из Task 1.
- Produces: `attempts.answer["hints"]` — уникальные целые индексы;
  `POST /team/{code}/hint` с телом `{"index": <int>}` и ответом `{"ok": true}`;
  `hint_count(answer)` ещё нет — он появится в Task 3.

- [ ] **Step 1: Записать падающие тесты**

Создать `tests/test_hints.py`:

```python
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
    assert "data-hint=" in page.text and page.text.count("data-hint=") == 2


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
```

- [ ] **Step 2: Прогнать тесты и убедиться, что они падают**

Run: `uv run pytest tests/test_hints.py -q`
Expected: FAIL — маршрута `/hint` нет (404), кнопок на странице нет, `hints`
есть в team-снимке.

- [ ] **Step 3: Отдавать подсказки и взятые индексы на страницу команды**

В `app/web/routes_team.py` в `_page`, в ветке `free_text`, перед возвратом
шаблона добавить:

```python
        answer = (attempt["answer"] or {}) if attempt else {}
        context |= {
            "hints": (task.payload.get("hints") or []) if task else [],
            "taken": answer.get("hints") or [],
        }
```

- [ ] **Step 4: Переписать `team/task_text.html`**

```jinja
{% extends "team/base.html" %}
{% macro hint_block(index, hint, taken, submitted) %}
  {% if index in taken %}
    <p class="hint"><span>{{ hint }}</span> <span class="hint-cost">−1 балл</span></p>
  {% elif not submitted %}
    <button type="button" class="hint-take" data-hint="{{ index }}">Взять подсказку · −1 балл</button>
  {% endif %}
{% endmacro %}
{% block content %}
  <div class="timer" data-deadline="{{ deadline }}" data-server-now="{{ server_now }}">--:--</div>
  <h1 class="contest-title">{{ contest.title }}</h1>
  {% if task and task.payload.prompt %}<p class="note">{{ task.payload.prompt }}</p>{% endif %}
  {% set images = task.payload.images if task else [] %}
  <div class="task-images">
    {% for image in images %}
      <figure class="task-image-cell">
        <img class="task-image" src="{{ image }}" alt="">
        {% if loop.index0 < hints|length %}
          {{ hint_block(loop.index0, hints[loop.index0], taken, submitted) }}
        {% endif %}
      </figure>
    {% endfor %}
  </div>
  {% if hints|length > images|length %}
    <div class="task-hints">
      {% for index in range(images|length, hints|length) %}
        {{ hint_block(index, hints[index], taken, submitted) }}
      {% endfor %}
    </div>
  {% endif %}
  <textarea id="answer-text" class="answer-text" rows="4" placeholder="Ответ"
            {% if submitted %}disabled{% endif %}>{{ text }}</textarea>
  {% if submitted %}
    <p class="done">Ответ принят</p>
  {% else %}
    <button id="finish" class="finish">Завершить досрочно</button>
  {% endif %}
{% endblock %}
```

- [ ] **Step 5: Добавить стили подсказок в `app/static/app.css`**

После `.task-image` (строка 159):

```css
.task-image-cell { display: flex; flex-direction: column; gap: .5rem; margin: 0; }
.hint, .hint-take { max-width: 22rem; }
.hint {
  margin: 0;
  padding: .5rem .75rem;
  background: rgba(184, 134, 11, .08);
  border-left: 3px solid var(--accent);
  border-radius: .25rem;
  color: var(--bs-secondary-color);
}
.hint-cost { color: var(--accent); white-space: nowrap; }
.hint-take {
  padding: .45rem .75rem;
  font: inherit;
  font-size: .95rem;
  color: var(--accent);
  background: transparent;
  border: 1px dashed var(--accent);
  border-radius: .5rem;
  cursor: pointer;
}
.hint-take:hover { background: rgba(184, 134, 11, .08); }
.task-hints { display: flex; flex-wrap: wrap; gap: 1rem; margin: 1rem 0; }
```

- [ ] **Step 6: Сохранять текст и подсказки вместе**

В `app/web/routes_team.py` в `team_answer` разделить ветки `free_text` и
`video_question`:

```python
    elif contest.kind == "free_text":
        answer = dict(attempt["answer"] or {})
        answer["text"] = str(payload.get("text") or "")
    elif contest.kind == "video_question":
        answer = {"text": str(payload.get("text") or "")}
```

Остальные ветки не меняются.

- [ ] **Step 7: Добавить маршрут взятия подсказки**

В `app/web/routes_team.py` после `team_answer`:

```python
@router.post("/team/{code}/hint")
async def team_hint(
    code: str,
    request: Request,
    payload: Annotated[dict, Body()],
    conn: Conn,
):
    team = _team(conn, code)
    run, contest, attempt = _open_contest(conn, team)
    if contest.kind != "free_text":
        raise HTTPException(status_code=400, detail="конкурс не поддерживает подсказки")
    if attempt["submitted"]:
        raise HTTPException(status_code=409, detail="ответ уже отправлен")
    deadline = team_deadline(run, team.id)
    now = time.time()
    if deadline is not None and now > deadline:
        raise HTTPException(status_code=409, detail="время вышло")
    task = get_task(conn, attempt["task_id"])
    hints = (task.payload.get("hints") or []) if task else []
    index = payload.get("index")
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(hints):
        raise HTTPException(status_code=400, detail="неверный номер подсказки")
    answer = dict(attempt["answer"] or {})
    taken = answer.get("hints") or []
    if index in taken:
        return {"ok": True}
    answer["hints"] = taken + [index]
    save_draft(conn, run, contest.id, team.id, attempt["task_id"], answer, now)
    broadcast_master(request.app, conn, run)
    return {"ok": True}
```

`_open_contest` уже отклоняет паузу и закрытый конкурс.

- [ ] **Step 8: Отправлять взятие подсказки из браузера**

В `app/static/team.js` после обработчиков радиокнопок добавить:

```js
  document.querySelectorAll('[data-hint]').forEach((button) => {
    button.addEventListener('click', async () => {
      const response = await fetch(location.pathname.replace(/\/$/, '') + '/hint', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ index: Number(button.dataset.hint) })
      });
      if (response.ok) location.reload();
    });
  });
```

- [ ] **Step 9: Вырезать подсказки из team-снимка**

В `app/web/views.py` в блоке `if role == "team" and team_id:` после вырезания
`answer_text` добавить:

```python
        if task_payload is not None:
            task_payload.pop("hints", None)
```

- [ ] **Step 10: Прогнать тесты**

Run: `uv run pytest tests/test_hints.py -q`
Expected: PASS.

- [ ] **Step 11: Полный набор и линтер**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты зелёные, ruff без замечаний.

- [ ] **Step 12: Остановиться на просмотр диффа**

Показать дифф по файлам задачи, коммит не делать.

- [ ] **Step 13: Закоммитить по команде пользователя**

```bash
git add app/templates/team/task_text.html app/static/team.js app/static/app.css app/web/routes_team.py app/web/views.py tests/test_hints.py
git commit --no-gpg-sign -m "feat: взятие подсказок в «Где логике?»"
```

---

### Task 3: Штраф в таблице баллов, CSV и разборе

**Files:**
- Modify: `app/domain/scoring.py` (после `score_single_choice`)
- Modify: `app/web/views.py:16-24` (`totals`)
- Modify: `app/domain/export.py:8-33` (`results_rows`)
- Modify: `app/web/routes_master.py:228-247` (строки разбора)
- Modify: `app/templates/master/review.html:31-35` (ячейка «Балл»)
- Test: `tests/test_hints.py` (три теста в конец файла)

**Interfaces:**
- Consumes: `attempts.answer["hints"]` из Task 2.
- Produces: `app.domain.scoring.hint_count(answer: Mapping | None) -> int`;
  в разборе у строки появляются `hints` (тексты), `base`, `effective`.

- [ ] **Step 1: Записать падающие тесты**

Добавить в `tests/test_hints.py`:

```python
async def test_hint_penalty_reduces_unscored_total(client, conn, seeded_c2):
    teams, contest = _open_hints(conn, seeded_c2)
    team = teams[0]
    await _save_hint(client, conn, seeded_c2, team, 0)
    await _save_hint(client, conn, seeded_c2, team, 1)
    board = snapshot(conn, find_run(conn, seeded_c2["event"].id), "master")
    totals = {team["id"]: team["total"] for team in board["teams"]}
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
    totals = {team["id"]: team["total"] for team in board["teams"]}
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
```

- [ ] **Step 2: Прогнать тесты и убедиться, что они падают**

Run: `uv run pytest tests/test_hints.py -q`
Expected: FAIL — штраф не учитывается в итогах, CSV и разборе.

- [ ] **Step 3: Добавить `hint_count`**

В `app/domain/scoring.py` после `score_single_choice`:

```python
def hint_count(answer: Mapping | None) -> int:
    raw = (answer or {}).get("hints") or []
    return len([index for index in raw if isinstance(index, int)])
```

- [ ] **Step 4: Учесть штраф в `totals`**

В `app/web/views.py` заменить тело `totals`:

```python
def totals(conn: sqlite3.Connection, run: Run) -> dict[str, int]:
    sums = {team.id: 0 for team in list_teams(conn, run.event_id)}
    rows = conn.execute(
        "SELECT team_id, computed, override FROM scores WHERE run_id = ?", (run.id,)
    ).fetchall()
    for row in rows:
        value = row["override"] if row["override"] is not None else row["computed"]
        sums[row["team_id"]] = sums.get(row["team_id"], 0) + value
    answers = conn.execute(
        "SELECT team_id, answer FROM attempts WHERE run_id = ?", (run.id,)
    ).fetchall()
    for row in answers:
        answer = json.loads(row["answer"]) if row["answer"] else None
        sums[row["team_id"]] = sums.get(row["team_id"], 0) - hint_count(answer)
    return sums
```

Добавить импорты `json` и `from app.domain.scoring import hint_count`.

- [ ] **Step 5: Учесть штраф в CSV**

В `app/domain/export.py` после словаря `scores` собрать штрафы:

```python
    penalties = {
        (row["contest_id"], row["team_id"]): hint_count(
            json.loads(row["answer"]) if row["answer"] else None
        )
        for row in conn.execute(
            "SELECT contest_id, team_id, answer FROM attempts WHERE run_id = ?", (run.id,)
        )
    }
```

и в строке результата вычесть:

```python
        {
            "team": team["name"],
            "contest": contest["title"],
            "points": scores.get((contest["id"], team["id"]), 0)
            - penalties.get((contest["id"], team["id"]), 0),
        }
```

Добавить импорты `json` и `from app.domain.scoring import hint_count`.

- [ ] **Step 6: Добавить подсказки и итог в строки разбора**

В `app/web/routes_master.py` в цикле по `list_attempts` (строки 229–246) перед
`rows.append` вычислить:

```python
        answer = attempt["answer"] or {}
        texts = (task.payload.get("hints") or []) if task else []
        hints = [
            texts[index]
            for index in answer.get("hints") or []
            if isinstance(index, int) and not isinstance(index, bool) and 0 <= index < len(texts)
        ]
        base = score["override"] if score["override"] is not None else score["computed"]
```

и добавить в словарь строки:

```python
                "hints": hints,
                "base": base,
                "effective": base - hint_count(answer),
```

Импортировать `hint_count` из `app.domain.scoring`.

- [ ] **Step 7: Показать штраф в разборе**

В `app/templates/master/review.html` ячейку «Ответ» дополнить подсказками:

```html
            <td>
              {{ row.answer }}
              {% if row.hints %}<div class="reason">Подсказки: {{ row.hints | join('; ') }}</div>{% endif %}
            </td>
```

Ячейку «Балл» (строки 31–35) заменить на:

```html
            <td>
              {% if row.hints %}
                {{ row.effective }}
                <div class="reason">{{ row.base }} − {{ row.hints|length }} за подсказки</div>
              {% else %}
                {{ row.computed }}
                {% if row.override is not none %}<strong> → {{ row.override }}</strong>{% endif %}
              {% endif %}
              {% if row.reason %}<div class="reason">{{ row.reason }}</div>{% endif %}
            </td>
```

- [ ] **Step 8: Прогнать тесты**

Run: `uv run pytest tests/test_hints.py -q`
Expected: PASS.

- [ ] **Step 9: Полный набор и линтер**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты зелёные, ruff без замечаний.

- [ ] **Step 10: Остановиться на просмотр диффа**

Показать дифф по файлам задачи, коммит не делать.

- [ ] **Step 11: Закоммитить по команде пользователя**

```bash
git add app/domain/scoring.py app/web/views.py app/domain/export.py app/web/routes_master.py app/templates/master/review.html tests/test_hints.py
git commit --no-gpg-sign -m "feat: штраф за подсказки в баллах, CSV и разборе"
```
