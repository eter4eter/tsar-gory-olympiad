# План: «Свояк» — категории сбоку, экран задания, крупная картинка, вспышка перехвата

> **Для агентов-исполнителей:** ОБЯЗАТЕЛЬНЫЙ ПОД-НАВЫК: используйте
> superpowers:subagent-driven-development (рекомендуется) или
> superpowers:executing-plans, чтобы выполнять план задачу за задачей. Шаги
> отмечаются чекбоксами (`- [ ]`).

**Goal:** Доска «Свояка» получает колонку категорий сбоку (экран и команды),
проектор при открытом вопросе не строит сетку вопросов и показывает крупную
картинку, а команда, забравшая перехват, на 2 секунды вспыхивает зелёным.

**Architecture:** Категория — отдельная строка `.quiz-row` (grid: колонка
категории + пять номиналов), текст категории вертикальный. На проекторе
`renderQuiz` не строит сетку при `board.current`; медиа вопроса
увеличивается, текст уменьшается по маркеру `data-quiz-media`. Вспышка —
атрибут `data-flash="steal"` на `.quiz` в шаблоне команды + CSS-анимация.

**Tech Stack:** Python 3.9, FastAPI, Jinja2, ванильный JS, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-13-quiz-board-side-categories-design.md`

## Global Constraints

- Python 3.9; схема БД, `QuizState` и подсчёт не меняются.
- Сетку на странице команды во время вопроса не убирать — только проектор.
- Вспышка — только команде, забравшей перехват (`phase == 'answering'`,
  `quiz.buzz == team.id`); при обычном выборе и после провала перехвата её нет.
- Тесты: `uv run pytest -q`; линтер: `uv run ruff check .`.
- Коммит — только после паузы на просмотр диффа и команды пользователя,
  отдельным коммитом файлы задачи, с `--no-gpg-sign`.

## Review Focus

1. Категория с одним вопросом: строка не разъезжается, пустые колонки
   остаются справа.
2. Длинная категория вертикально не вылезает из своей колонки.
3. Вопрос без медиа: текст остаётся крупным, пустого места медиа не создаёт.
4. Провал перехвата и переход хода запасному выбирающему не даёт вспышки.
5. Возврат к доске после ответа снова строит сетку на проекторе.

---

### Task 1: Страница команды — категории сбоку и зелёная вспышка

**Files:**
- Modify: `app/templates/team/quiz.html`
- Modify: `app/static/app.css:185-210`
- Test: `tests/test_quiz_flow.py`

**Interfaces:**
- Consumes: `questions` (список заданий с `category`, `value`, `status`),
  `quiz` (`QuizState`, поля `phase`, `buzz`), `team.id` — уже переданы
  странице в `routes_team.py:92-111`.
- Produces: разметку `.quiz-row` / `.quiz-category` (её же повторит Task 2 на
  проекторе) и атрибут `data-flash="steal"` на `.quiz`.

- [x] **Step 1: Записать падающие тесты**

Добавить в `tests/test_quiz_flow.py` после `test_quiz_cell_centers_text`:

```python
async def test_team_quiz_board_has_side_categories(client, seeded_quiz):
    page = await client.get(f"/team/{seeded_quiz['teams'][0].id}")
    assert 'class="quiz-row"' in page.text
    row = page.text.split('class="quiz-row"', 1)[1]
    assert row.index('class="quiz-category"') < row.index('class="quiz-cell"')
```

(импорт `create_task` добавить к существующему
`from app.store.content import …` — он нужен тесту ниже.)

```python
def test_quiz_categories_are_vertical_side_column():
    css = (Path(__file__).resolve().parents[1] / "app/static/app.css").read_text()
    row = css.split(".quiz-row {", 1)[1].split("}", 1)[0]
    category = css.split(".quiz-category {", 1)[1].split("}", 1)[0]
    assert "grid-template-columns: 2.5rem repeat(5, minmax(6rem, 1fr));" in row
    assert "writing-mode: vertical-rl;" in category
    assert "rotate(180deg)" in category
    assert "overflow: hidden;" in category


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
    assert ">Б<" in rows[1]
    assert ">40<" in rows[1]
    assert ">10<" not in rows[1]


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
```

- [x] **Step 2: Прогнать тесты и убедиться, что они падают**

Run: `uv run pytest tests/test_quiz_flow.py -q -k "side_categories or flash"`
Expected: FAIL — нет `.quiz-row`, нет правил `.quiz-row`/вертикальной категории,
нет `data-flash`.

- [x] **Step 3: Перестроить сетку команды на строки категорий**

В `app/templates/team/quiz.html` заменить блок `<div class="quiz-grid"> … </div>`
на строки; категория —первый элемент строки:

```html
    <div class="quiz-grid">
      {% for category, items in questions|groupby("category") %}
        <div class="quiz-row">
          <div class="quiz-category">{{ category }}</div>
          {% for item in items %}
            {% if item.status == 'open' %}
              <button class="quiz-cell" data-task="{{ item.id }}"
                      {% if not is_chooser or quiz.phase != 'select' %}disabled{% endif %}>
                {{ item.value }}
              </button>
            {% else %}
              <span class="quiz-cell closed">{{ item.value }}</span>
            {% endif %}
          {% endfor %}
        </div>
      {% endfor %}
    </div>
```

В корневом `<div class="quiz" …>` добавить атрибут вспышки:

```html
       data-team="{{ team.id }}" data-watch="/team/{{ team.id }}/events"
       {% if quiz.phase == 'answering' and quiz.buzz == team.id %}data-flash="steal"{% endif %}>
```

- [x] **Step 4: Заменить стили доски в `app/static/app.css`**

Правила `.quiz-grid` / `.quiz-category` (сейчас `grid-template-columns:
repeat(5, …)` и `grid-column: span 5`) заменить на:

```css
.quiz-grid { display: flex; flex-direction: column; gap: .5rem; margin: 1.5rem 0; }
.quiz-row { display: grid; grid-template-columns: 2.5rem repeat(5, minmax(6rem, 1fr)); gap: .5rem; }

.quiz-category {
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  writing-mode: vertical-rl;
  transform: rotate(180deg);
  color: var(--bs-secondary-color);
  letter-spacing: .18em;
  text-transform: uppercase;
  font-size: .85rem;
}
```

После `.quiz-cell:disabled` добавить вспышку:

```css
@keyframes quiz-steal-flash { from { background: #1f7a3f; } to { background: transparent; } }
.quiz[data-flash="steal"] { animation: quiz-steal-flash 2s ease-out; border-radius: .75rem; }
```

- [x] **Step 5: Прогнать тесты**

Run: `uv run pytest tests/test_quiz_flow.py -q`
Expected: PASS, включая существующие тесты «Свояка».

- [x] **Step 6: Полный набор и линтер**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты зелёные, ruff без замечаний.

- [x] **Step 7: Остановиться на просмотр диффа**

Показать `git status --short` и `git diff` по файлам задачи, коммит не делать.

- [x] **Step 8: Закоммитить по команде пользователя**

```bash
git add app/templates/team/quiz.html app/static/app.css tests/test_quiz_flow.py
git commit --no-gpg-sign -m "feat: «Свояк» — категории сбоку и зелёная вспышка перехвата"
```

---

### Task 2: Проектор — категории сбоку, вопрос без сетки, крупная картинка

**Files:**
- Modify: `app/static/screen.js` (функция `renderQuiz`)
- Modify: `app/static/screen.css`
- Modify: `app/templates/screen/base.html:2-6`
- Test: `tests/test_quiz_flow.py`

**Interfaces:**
- Consumes: `board.tasks` (`id`, `category`, `value`, `status`), `board.current`
  (`text`, `media`), `state` — форма уже описана в
  `app/web/views.py:82-111`.
- Produces: разметку `.quiz-row` на экране (совпадает с Task 1), атрибут
  `data-quiz-media="yes|no"` на `body` и утилиту `renderQuizGrid(tasks)`.

- [x] **Step 1: Записать падающие тесты**

Добавить в `tests/test_quiz_flow.py` после тестов Task 1:

```python
def test_screen_board_rows_have_side_categories():
    css = (Path(__file__).resolve().parents[1] / "app/static/screen.css").read_text()
    row = css.split('[data-scene="quiz"] .quiz-row {', 1)[1].split("}", 1)[0]
    category = css.split('[data-scene="quiz"] .quiz-category {', 1)[1].split("}", 1)[0]
    assert "grid-template-columns: 3.2rem repeat(5, minmax(9rem, 1fr));" in row
    assert "writing-mode: vertical-rl;" in category
    assert "rotate(180deg)" in category


def test_screen_skips_question_grid_when_task_open():
    js = (Path(__file__).resolve().parents[1] / "app/static/screen.js").read_text()
    body = js.split("function renderQuiz(", 1)[1].split("function renderVideo(", 1)[0]
    assert "if (!board.current) renderQuizGrid(tasks);" in body


def test_screen_enlarges_question_media():
    css = (Path(__file__).resolve().parents[1] / "app/static/screen.css").read_text()
    media = css.split('[data-scene="quiz"][data-quiz-stage="question"] .question-media img,', 1)[1]
    media = media.split("}", 1)[0]
    assert "max-height: 62vh;" in media
    assert "max-width: 88vw;" in media
    assert '[data-quiz-media="yes"] .quiz-question-screen { font-size: 2.4rem; }' in css


async def test_screen_marks_question_with_media(client, conn, seeded_quiz):
    teams = seeded_quiz["teams"]
    contest = seeded_quiz["contest"]
    _, question_30 = list_tasks(conn, contest.id)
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
```

Импорты: к существующему `from app.store.content import get_contest, get_task, list_tasks`
добавить `update_task`. В `test_screen_marks_question_stage` (вопрос без медиа)
добавить строку:

```python
    assert 'data-quiz-media="no"' in page.text
```

- [x] **Step 2: Прогнать тесты и убедиться, что они падают**

Run: `uv run pytest tests/test_quiz_flow.py -q -k "screen_"`
Expected: FAIL — нет `.quiz-row`/вертикальной категории, нет
`renderQuizGrid`, нет `62vh`/`88vw`, нет `data-quiz-media`.

- [x] **Step 3: Собрать доску строками в `renderQuizGrid(tasks)`**

В `app/static/screen.js` вынести построение сетки из `renderQuiz` в функцию и
вызывать её только без открытого вопроса:

```js
  function renderQuizGrid(tasks) {
    let category = null;
    let row = null;
    tasks.forEach((task) => {
      if (task.category !== category) {
        category = task.category;
        row = document.createElement('div');
        row.className = 'quiz-row';
        const head = document.createElement('div');
        head.className = 'quiz-category';
        head.textContent = category;
        row.append(head);
        quizBox.append(row);
      }
      const cell = document.createElement('div');
      cell.className = 'quiz-cell' + (task.status === 'closed' ? ' closed' : '');
      cell.textContent = String(task.value);
      row.append(cell);
    });
  }
```

В `renderQuiz` вместо цикла по `tasks`:

```js
    quizBox.textContent = '';
    if (!board.current) renderQuizGrid(tasks);
```

и рядом выставить маркер медиа:

```js
    body.dataset.quizMedia =
      board.current && (board.current.media || []).length ? 'yes' : 'no';
```

В ветке «вопросов нет» (`if (!tasks.length)`) сбросить
`body.dataset.quizMedia = 'no';`.

- [x] **Step 4: Стили строк, вертикальной категории и крупного медиа в `screen.css`**

`.quiz-board` перестаёт быть сеткой:

```css
[data-scene="quiz"] .quiz-board {
  display: flex;
  flex-direction: column;
  gap: .6rem;
  min-width: 62vw;
}

[data-scene="quiz"] .quiz-row {
  display: grid;
  grid-template-columns: 3.2rem repeat(5, minmax(9rem, 1fr));
  gap: .6rem;
}
```

`.quiz-category` — без `grid-column: span 5` и `padding-top`, зато вертикально:

```css
[data-scene="quiz"] .quiz-category {
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  writing-mode: vertical-rl;
  transform: rotate(180deg);
  color: #8b8f9a;
  letter-spacing: .2em;
  text-transform: uppercase;
  font-size: 1.1rem;
}
```

Медиа вопроса увеличить, текст при медиа уменьшить:

```css
[data-scene="quiz"][data-quiz-stage="question"] .question-media img,
[data-scene="quiz"][data-quiz-stage="question"] .question-media video {
  max-width: 88vw;
  max-height: 62vh;
}

[data-quiz-media="yes"] .quiz-question-screen { font-size: 2.4rem; }
```

- [x] **Step 5: Маркер медиа в начальном состоянии `screen/base.html`**

На `<body class="screen" …>` добавить:

```html
      data-quiz-media="{% if state.board and state.board.current and state.board.current.media %}yes{% else %}no{% endif %}"
```

- [x] **Step 6: Прогнать тесты**

Run: `uv run pytest tests/test_quiz_flow.py -q`
Expected: PASS.

- [x] **Step 7: Полный набор и линтер**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты зелёные, ruff без замечаний.

- [x] **Step 8: Остановиться на просмотр диффа**

Показать `git status --short` и `git diff` по файлам задачи, коммит не делать.

- [x] **Step 9: Закоммитить по команде пользователя**

```bash
git add app/static/screen.js app/static/screen.css app/templates/screen/base.html tests/test_quiz_flow.py
git commit --no-gpg-sign -m "feat: «Свояк» — на экране только вопрос и крупная картинка"
```
