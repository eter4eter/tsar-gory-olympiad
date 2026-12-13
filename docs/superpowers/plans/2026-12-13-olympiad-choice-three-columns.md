# План: задания с выбором ответа в три колонки

> **Для агентов-исполнителей:** ОБЯЗАТЕЛЬНЫЙ ПОД-НАВЫК: используйте
> superpowers:subagent-driven-development (рекомендуется) или
> superpowers:executing-plans, чтобы выполнять план задача за задачей. Шаги
> отмечаются чекбоксами (`- [ ]`).

**Goal:** Свести фото, текст задания и варианты ответов в одну равновысокую
сетку на страницах задания и ответов команд у конкурсов `multi_choice3` и
`single_choice`.

**Architecture:** Одна обёртка `.task-layout` с CSS grid; число колонок задают
модификаторы `task-layout-photo` (есть фото) и `task-layout-text` (есть текст),
которые шаблон ставит по наличию полей. Порядок детей в DOM — фото, текст,
ответы — он же порядок колонок и порядок складывания в столбик на узком экране.
Подсчёт баллов, API и данные не меняются.

**Tech Stack:** Python 3.9, FastAPI, Jinja2, голый CSS, pytest, httpx, ruff.

**Spec:** `docs/superpowers/specs/2026-12-13-olympiad-choice-three-columns-design.md`

## Global Constraints

- Целевой Python — 3.9: без `match`, `X | Y` в аннотациях рантайма и новых
  встроенных generic-подсказок в шаблонах не появляется.
- Схема БД, домен (`app/domain`), маршруты и `payload`/`answer` заданий не
  меняются. Правка только в шаблонах команд, `app/static/app.css` и тестах.
- Bootstrap подключается только локальным CSS; внешних ссылок не добавляем.
- Сетка — CSS grid; `float` для портрета не используется.
- Значения из спеки: текст 1.15rem, межстрочный 1.6; фото не выше 22rem,
  на узком экране 14rem; перелом на `max-width: 60rem`; пропорции
  `minmax(10rem, 18rem)` + `1.1fr` + `1fr`; текст вертикально по центру.
- Тесты: `uv run pytest -q`. Линтер: `uv run ruff check .`, длина строки 100.
- Коммит — только после паузы на просмотр диффа и команды пользователя;
  отдельным коммитом только файлы задачи, с `--no-gpg-sign`.

## Review Focus

1. Задание с примечанием, но без портрета — две колонки, текст не уезжает в
   узкую первую колонку и пустой колонки фото нет.
2. Задание с портретом, но без примечания — фото остаётся в колонке 18rem,
   утверждения занимают остальное, а не половину.
3. Задание без портрета и без примечания — утверждения на всю ширину.
4. Экран уже 60rem — колонки складываются в столбик, фото не выше 14rem,
   горизонтальной прокрутки нет.
5. Длинное примечание выше фото — ряд растёт по тексту, текст не обрезается
   (`max-height`/`overflow` на `.task-text .note` отсутствуют).

---

### Task 1: Страница задания «Исправленному верить» в три колонки

**Files:**
- Modify: `app/templates/team/task_multi.html:3-22`
- Modify: `app/static/app.css:41-55` (добавить правила после `.note`, строку 41)
- Test: `tests/test_team_answers.py:89-121` (замена двух тестов на ряд
  `task-hero`)

**Interfaces:**
- Consumes: `task.payload.note`, `task.payload.portrait`,
  `task.payload.statements`, контекст `selected`, `submitted` — без изменений.
- Produces: обёртка `<div class="task-layout ...">`, её модификаторы
  `task-layout-photo` и `task-layout-text`, классы `.task-photo`, `.task-text`,
  `.task-answers`; CSS-правила `.task-layout*`. Задачи 2 и 3 используют эти же
  классы и правила, ничего не переопределяя.

- [ ] **Step 1: Записать падающие тесты раскладки**

В `tests/test_team_answers.py` удалить `test_note_and_portrait_use_centered_hero_row`
и `test_portrait_layout_is_centered_flex_row`, вставить вместо них:

```python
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
    both = css.split(".task-layout-photo.task-layout-text {", 1)[1].split("}", 1)[0]
    note = css.split(".task-text .note {", 1)[1].split("}", 1)[0]
    narrow = css.split("@media (max-width: 60rem) {", 1)[1].split("\n}", 1)[0]
    assert "display: grid;" in layout
    assert "align-items: stretch;" in layout
    assert both.count("minmax(") == 3
    assert "max-height: 14rem;" in narrow
    assert "max-height" not in note
    assert "overflow" not in note
```

- [ ] **Step 2: Прогнать тесты и убедиться, что они падают**

Run: `uv run pytest tests/test_team_answers.py -q`
Expected: FAIL — на странице задания нет `task-layout`, есть `task-hero`;
`test_task_layout_css_is_equal_height_grid` падает на `split(".task-layout {")`.

- [ ] **Step 3: Переписать разметку `team/task_multi.html`**

Заменить строки 3–22 (от `{% set statements %}` до счётчика включительно) на:

```jinja
  {% set statements = task.payload.statements if task else [] %}
  <div class="timer" data-deadline="{{ deadline }}" data-server-now="{{ server_now }}">--:--</div>
  <h1 class="contest-title">{{ contest.title }}</h1>
  <div class="task-layout{% if task and task.payload.portrait %} task-layout-photo{% endif %}{% if task and task.payload.note %} task-layout-text{% endif %}">
    {% if task and task.payload.portrait %}
      <figure class="task-photo">
        <img class="portrait" src="{{ task.payload.portrait }}" alt="">
      </figure>
    {% endif %}
    {% if task and task.payload.note %}
      <div class="task-text"><p class="note">{{ task.payload.note }}</p></div>
    {% endif %}
    <div class="task-answers">
      <div class="statements">
        {% for statement in statements %}
          <label class="statement">
            <input type="checkbox" name="statement" value="{{ statement.id }}"
                   {% if statement.id in selected %}checked{% endif %}
                   {% if submitted %}disabled{% endif %}>
            <span>{{ statement.text }}</span>
          </label>
        {% endfor %}
      </div>
      <p class="counter" id="counter">выбрано {{ selected|length }} из 3</p>
    </div>
  </div>
  {% if submitted %}
    <p class="done">Ответ принят</p>
  {% else %}
    <button id="finish" class="finish">Завершить досрочно</button>
  {% endif %}
```

Имена `statement`, `counter`, `finish` не меняются: на них завязан `team.js`.

- [ ] **Step 4: Добавить CSS сетки в `app/static/app.css`**

После правила `.note` (строка 41) вставить:

```css
.task-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 1.5rem;
  align-items: stretch;
  margin: 1rem 0 1.5rem;
}

.task-layout-text { grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); }

.task-layout-photo { grid-template-columns: minmax(10rem, 18rem) minmax(0, 1fr); }

.task-layout-photo.task-layout-text {
  grid-template-columns: minmax(10rem, 18rem) minmax(0, 1.1fr) minmax(0, 1fr);
}

.task-photo {
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0;
}

.task-photo .portrait { width: auto; max-width: 100%; max-height: 22rem; border-radius: .5rem; }

.task-text { display: flex; align-items: center; }

.task-text .note { font-size: 1.15rem; line-height: 1.6; max-width: none; margin: 0; }

.task-answers { display: flex; flex-direction: column; gap: .75rem; }

.task-layout .statements,
.task-layout .options,
.task-answers .counter { margin: 0; }

@media (max-width: 60rem) {
  .task-layout-text,
  .task-layout-photo,
  .task-layout-photo.task-layout-text { grid-template-columns: minmax(0, 1fr); }

  .task-photo .portrait { max-height: 14rem; }
}
```

Правила `.task-hero`, `.task-hero .note` и `.portrait` пока не трогаем: их
ещё использует `team/answers.html` (Task 2).

- [ ] **Step 5: Прогнать тесты раскладки**

Run: `uv run pytest tests/test_team_answers.py -q`
Expected: PASS.

- [ ] **Step 6: Прогнать полный набор и линтер**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты зелёные, ruff без замечаний.

- [ ] **Step 7: Остановиться на просмотр диффа**

Показать `git status --short`, `git diff --stat` и `git diff` по файлам задачи,
коммит не делать — ждать команды пользователя.

- [ ] **Step 8: Закоммитить по команде пользователя**

```bash
git add app/templates/team/task_multi.html app/static/app.css tests/test_team_answers.py
git commit --no-gpg-sign -m "feat: задание «Исправленному верить» в три колонки"
```

---

### Task 2: Страница ответов «Исправленному верить» и удаление старой вёрстки

**Files:**
- Modify: `app/templates/team/answers.html:7-19`
- Modify: `app/static/app.css:43-53` (удалить `.task-hero`, `.task-hero .note`,
  `.portrait`)
- Test: `tests/test_team_answers.py` (добавить тест ответов и тест удаления CSS)

**Interfaces:**
- Consumes: классы `.task-layout`, `.task-layout-photo`, `.task-layout-text`,
  `.task-photo`, `.task-text` из Task 1.
- Produces: страница ответов с той же сеткой; `app.css` без `.task-hero` —
  Task 3 на неё не опирается.

- [ ] **Step 1: Записать падающие тесты**

Добавить в `tests/test_team_answers.py`:

```python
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
```

- [ ] **Step 2: Прогнать тесты и убедиться, что они падают**

Run: `uv run pytest tests/test_team_answers.py -q`
Expected: FAIL — страница ответов всё ещё рисует `task-hero`; в CSS есть
`.task-hero`.

- [ ] **Step 3: Переписать ветку `multi_choice3` в `team/answers.html`**

Строки 7–19 заменить на:

```jinja
        <div class="task-layout{% if task.payload.portrait %} task-layout-photo{% endif %}{% if task.payload.note %} task-layout-text{% endif %}">
          {% if task.payload.portrait %}
            <figure class="task-photo">
              <img class="portrait" src="{{ task.payload.portrait }}" alt="">
            </figure>
          {% endif %}
          {% if task.payload.note %}
            <div class="task-text"><p class="note">{{ task.payload.note }}</p></div>
          {% endif %}
          <div class="statements">
            {% for statement in task.payload.statements %}
              <div class="statement{% if statement.id in task.answer.correct %} answer-right{% elif selected and statement.id in selected %} answer-wrong{% endif %}">
                <span>{{ statement.text }}</span>
              </div>
            {% endfor %}
          </div>
        </div>
```

- [ ] **Step 4: Удалить старые правила из `app/static/app.css`**

Удалить блоки `.task-hero { ... }`, `.task-hero .note { ... }` (строки 43–51)
и правило `.portrait { width: auto; max-width: 18rem; border-radius: .5rem; }`
(строка 53). Правило `.task-photo .portrait` из Task 1 остаётся.

- [ ] **Step 5: Прогнать тесты раскладки**

Run: `uv run pytest tests/test_team_answers.py -q`
Expected: PASS.

- [ ] **Step 6: Прогнать полный набор и линтер**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты зелёные, ruff без замечаний.

- [ ] **Step 7: Остановиться на просмотр диффа**

Показать дифф по файлам задачи, коммит не делать.

- [ ] **Step 8: Закоммитить по команде пользователя**

```bash
git add app/templates/team/answers.html app/static/app.css tests/test_team_answers.py
git commit --no-gpg-sign -m "feat: страница ответов «Исправленному верить» в три колонки"
```

---

### Task 3: «Пятый лишний» в две колонки на обеих страницах

**Files:**
- Modify: `app/templates/team/task_single.html:5-15`
- Modify: `app/templates/team/answers.html:21-31`
- Test: `tests/test_team_answers.py` (три теста)

**Interfaces:**
- Consumes: `.task-layout`, `.task-layout-text`, `.task-text`, `.task-layout
  .options` из Task 1.
- Produces: у `single_choice` без `prompt` обёртка без модификатора — варианты
  на всю ширину; пояснение на странице ответов вне сетки.

- [ ] **Step 1: Записать падающие тесты**

Добавить в `tests/test_team_answers.py`:

```python
async def test_single_choice_task_uses_two_column_layout(client, conn, seeded_c3):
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
    assert 'class="task-layout task-layout-text"' in page.text
    assert page.text.index('class="task-text"') < page.text.index('class="options"')


async def test_single_choice_task_without_prompt_fills_width(client, conn, seeded_c3):
    teams = seeded_c3["teams"]
    task = list_tasks(conn, seeded_c3["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"items": [{"id": "i1", "text": "Алкалоз"}, {"id": "i3", "text": "Ацидоз"}]},
        answer={"correct": "i3"},
    )
    page = await client.get(f"/team/{teams[0].id}")
    assert 'class="task-layout"' in page.text
    assert "task-layout-text" not in page.text


async def test_single_choice_answers_put_explanation_under_columns(client, conn, seeded_c3):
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
    assert 'class="task-layout task-layout-text"' in page.text
    assert page.text.rindex('class="option') < page.text.index('class="answer-explanation"')
```

- [ ] **Step 2: Прогнать тесты и убедиться, что они падают**

Run: `uv run pytest tests/test_team_answers.py -q`
Expected: FAIL — у страниц `single_choice` нет `task-layout`, пояснение стоит
до закрытия вариантов.

- [ ] **Step 3: Переписать разметку `team/task_single.html`**

Строки 5–15 заменить на:

```jinja
  <div class="task-layout{% if task and task.payload.prompt %} task-layout-text{% endif %}">
    {% if task and task.payload.prompt %}
      <div class="task-text"><p class="note">{{ task.payload.prompt }}</p></div>
    {% endif %}
    <div class="options">
      {% for item in items %}
        <label class="option">
          <input type="radio" name="option" value="{{ item.id }}"
                 {% if item.id == selected %}checked{% endif %}
                 {% if submitted %}disabled{% endif %}>
          <span>{{ item.text }}</span>
        </label>
      {% endfor %}
    </div>
  </div>
```

Тело цикла — прежнее; меняется только обёртка вокруг него.

- [ ] **Step 4: Переписать ветку `single_choice` в `team/answers.html`**

Строки 21–31 заменить на:

```jinja
        <div class="task-layout{% if task.payload.prompt %} task-layout-text{% endif %}">
          {% if task.payload.prompt %}
            <div class="task-text"><p class="note">{{ task.payload.prompt }}</p></div>
          {% endif %}
          <div class="options">
            {% for item in items %}
              <div class="option{% if item.id == task.answer.correct %} answer-right{% elif selected and item.id == selected %} answer-wrong{% endif %}">
                <span>{{ item.text }}</span>
              </div>
            {% endfor %}
          </div>
        </div>
        {% if task.answer.explanation %}
          <div class="answer-explanation">{{ task.answer.explanation }}</div>
        {% endif %}
```

- [ ] **Step 5: Прогнать тесты раскладки**

Run: `uv run pytest tests/test_team_answers.py -q`
Expected: PASS.

- [ ] **Step 6: Прогнать полный набор и линтер**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты зелёные, ruff без замечаний.

- [ ] **Step 7: Остановиться на просмотр диффа**

Показать дифф по файлам задачи, коммит не делать.

- [ ] **Step 8: Закоммитить по команде пользователя**

```bash
git add app/templates/team/task_single.html app/templates/team/answers.html tests/test_team_answers.py
git commit --no-gpg-sign -m "feat: задание «Пятого лишнего» в две колонки"
```
