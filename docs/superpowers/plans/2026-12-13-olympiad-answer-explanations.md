# План: пояснение к правильному ответу в двух конкурсах

> **Для агентов-исполнителей:** ОБЯЗАТЕЛЬНЫЙ ПОД-НАВЫК: используйте
> superpowers:subagent-driven-development (рекомендуется) или
> superpowers:executing-plans, чтобы выполнять план задачу за задачей. Шаги
> отмечаются чекбоксами (`- [ ]`).

**Goal:** Добавить необязательное пояснение к правильному ответу в
«Исправленному верить» (`multi_choice3`) и «Где логике?» (`free_text`) —
в формах заданий и на странице ответов команды.

**Architecture:** Повторяет устройство «Пятого лишнего»: `answer["explanation"]`,
поле `explanation` в формах создания и правки, блок `.answer-explanation` на
странице ответов. Схема БД не меняется.

**Tech Stack:** Python 3.9, FastAPI, Jinja2, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-13-olympiad-answer-explanations-design.md`

## Global Constraints

- Python 3.9; схема БД и домен не меняются.
- Формы сливают `payload`/`answer` с существующими значениями; семантика
  поля как у `single_choice`: `if "explanation" in form`, пустая строка удаляет
  ключ, отсутствие поля сохраняет.
- Тесты: `uv run pytest -q`; линтер: `uv run ruff check .`.
- Коммит — только после паузы на просмотр диффа и команды пользователя;
  отдельным коммитом только файлы задачи, с `--no-gpg-sign`.

## Review Focus

1. Форма без поля `explanation` (старый клиент, прямой POST) сохраняет
   сохранённое пояснение.
2. Пустое поле убирает пояснение, а не оставляет пустой блок.
3. Задание без пояснения выглядит и считается как раньше.
4. Пояснение не появляется на странице задания до завершения конкурса.
5. «Пятый лишний» не меняется.

---

### Task 1: Данные, формы и валидация

**Files:**
- Modify: `app/web/config_forms.py` (ветки `multi_choice3` и `free_text`)
- Modify: `app/web/routes_config.py:218-241` (`_validate_task`)
- Modify: `app/templates/master/tasks.html` (формы правки: строки 20–70;
  формы создания: строки 155–204)
- Test: `tests/test_edit_tasks.py`

**Interfaces:**
- Consumes: форма задания `multi_choice3` (`statement_id`, `statement_text`,
  `correct`) и `free_text` (`prompt`, `images`, `hints`, `reference`).
- Produces: `task.answer["explanation"]` — необязательная непустая строка у
  обоих видов. Task 2 читает этот ключ.

- [x] **Step 1: Записать падающие тесты**

Добавить в `tests/test_edit_tasks.py`:

```python
async def test_multi_choice_explanation_from_form(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "no": "9",
            "statement_id": [""],
            "statement_text": ["A"],
            "correct": ["0"],
            "explanation": "Потому что так",
        },
        follow_redirects=False,
    )
    task = next(t for t in list_tasks(conn, contest.id) if t.no == 9)
    assert task.answer["explanation"] == "Потому что так"


async def test_multi_choice_explanation_kept_when_absent_from_form(
    master_client, conn, seeded_c1
):
    task = list_tasks(conn, seeded_c1["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"statements": [{"id": "s1", "text": "A"}]},
        answer={"correct": ["s1"], "explanation": "Сохранённое пояснение"},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "statement_id": ["s1"],
            "statement_text": ["A"],
            "correct": ["0"],
        },
        follow_redirects=False,
    )
    assert get_task(conn, task.id).answer["explanation"] == "Сохранённое пояснение"


async def test_multi_choice_empty_explanation_removed(master_client, conn, seeded_c1):
    task = list_tasks(conn, seeded_c1["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"statements": [{"id": "s1", "text": "A"}]},
        answer={"correct": ["s1"], "explanation": "Старое"},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "statement_id": ["s1"],
            "statement_text": ["A"],
            "correct": ["0"],
            "explanation": "",
        },
        follow_redirects=False,
    )
    assert "explanation" not in get_task(conn, task.id).answer


async def test_free_text_explanation_from_form(master_client, conn, seeded_event):
    contest = seeded_event["c2"]
    await master_client.post(
        f"/master/contests/{contest.id}/tasks",
        data={
            "no": "4",
            "prompt": "Где логика?",
            "images": "",
            "reference": "ответ",
            "explanation": "Потому что метаболизм",
        },
        follow_redirects=False,
    )
    task = next(t for t in list_tasks(conn, contest.id) if t.no == 4)
    assert task.answer["explanation"] == "Потому что метаболизм"


async def test_free_text_explanation_kept_when_absent_from_form(master_client, conn, seeded_c2):
    task = list_tasks(conn, seeded_c2["contest"].id)[0]
    update_task(
        conn,
        task.id,
        payload={"prompt": "Где логика?", "images": []},
        answer={"reference": "ответ", "explanation": "Сохранённое пояснение"},
    )
    await master_client.post(
        f"/master/tasks/{task.id}",
        data={
            "no": str(task.no),
            "prompt": "Где логика?",
            "images": "",
            "reference": "ответ",
        },
        follow_redirects=False,
    )
    assert get_task(conn, task.id).answer["explanation"] == "Сохранённое пояснение"
```

- [x] **Step 2: Прогнать тесты и убедиться, что они падают**

Run: `uv run pytest tests/test_edit_tasks.py -q`
Expected: FAIL — `KeyError: 'explanation'` при создании; при правке пояснение
теряется.

- [x] **Step 3: Собирать пояснение в `build_task` для `multi_choice3`**

В `app/web/config_forms.py` в ветке `multi_choice3` после
`answer["correct"] = correct` добавить:

```python
        if "explanation" in form:
            explanation = str(form.get("explanation") or "").strip()
            if explanation:
                answer["explanation"] = explanation
            else:
                answer.pop("explanation", None)
```

- [x] **Step 4: Собирать пояснение в `build_task` для `free_text`**

В ветке `free_text` после `answer["reference"] = reference` добавить тот же
блок.

- [x] **Step 5: Проверять пояснение в `_validate_task`**

В `app/web/routes_config.py` в ветке `multi_choice3` после проверки
`statements`/`correct` и в ветке `free_text` после проверки `hints` добавить:

```python
        if "explanation" in answer and not isinstance(answer["explanation"], str):
            raise HTTPException(status_code=400, detail="пояснение — строка")
```

- [x] **Step 6: Добавить поле в формы `master/tasks.html`**

В ветке `multi_choice3` формы правки и формы создания — после `fieldset` с
утверждениями:

```html
          <label class="col-12">Пояснение к верному ответу
            <textarea class="form-control" name="explanation" rows="2">{{ task.answer.explanation or '' }}</textarea>
          </label>
```

В формах создания — с пустым содержимым textarea:

```html
      <label class="col-12">Пояснение к верному ответу
        <textarea class="form-control" name="explanation" rows="2"></textarea>
      </label>
```

В ветке `free_text` обеих форм — после поля «Эталон» (правка — со значением
`{{ task.answer.explanation or '' }}`, создание — пустое).

- [x] **Step 7: Прогнать тесты**

Run: `uv run pytest tests/test_edit_tasks.py -q`
Expected: PASS, включая существующие тесты форм.

- [x] **Step 8: Полный набор и линтер**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты зелёные, ruff без замечаний.

- [x] **Step 9: Остановиться на просмотр диффа**

Показать `git status --short`, `git diff --stat` и `git diff` по файлам задачи,
коммит не делать.

- [x] **Step 10: Закоммитить по команде пользователя**

```bash
git add app/web/config_forms.py app/web/routes_config.py app/templates/master/tasks.html tests/test_edit_tasks.py
git commit --no-gpg-sign -m "feat: пояснение к ответу в «Исправленному верить» и «Где логике?»"
```

---

### Task 2: Показ пояснения на странице ответов

**Files:**
- Modify: `app/templates/team/answers.html:6-23` (ветка `multi_choice3`) и
  `app/templates/team/answers.html:40-48` (ветка `free_text`)
- Test: `tests/test_team_answers.py`

**Interfaces:**
- Consumes: `task.answer["explanation"]` из Task 1.
- Produces: блок `.answer-explanation` под правильным ответом после завершения
  конкурса.

- [x] **Step 1: Записать падающие тесты**

Добавить в `tests/test_team_answers.py`:

```python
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
```

- [x] **Step 2: Прогнать тесты и убедиться, что они падают**

Run: `uv run pytest tests/test_team_answers.py -q`
Expected: FAIL — пояснения нет на странице ответов.

- [x] **Step 3: Показать пояснение у `multi_choice3`**

В `app/templates/team/answers.html` в ветке `multi_choice3` после закрытия
`</div>` обёртки `.task-layout` добавить:

```html
        {% if task.answer.explanation %}
          <div class="answer-explanation">{{ task.answer.explanation }}</div>
        {% endif %}
```

- [x] **Step 4: Показать пояснение у `free_text`**

В ветке `free_text` после `Правильный ответ: …` добавить тот же блок.

- [x] **Step 5: Прогнать тесты**

Run: `uv run pytest tests/test_team_answers.py -q`
Expected: PASS.

- [x] **Step 6: Полный набор и линтер**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты зелёные, ruff без замечаний.

- [x] **Step 7: Остановиться на просмотр диффа**

Показать дифф по файлам задачи, коммит не делать.

- [x] **Step 8: Закоммитить по команде пользователя**

```bash
git add app/templates/team/answers.html tests/test_team_answers.py
git commit --no-gpg-sign -m "feat: показ пояснения к ответу после конкурса"
```
