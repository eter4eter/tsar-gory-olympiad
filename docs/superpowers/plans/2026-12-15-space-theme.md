# Космическая тема команд и экрана Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Перевести страницы команд и экран на тёмную космическую тему с фоном `дЃ≠.svg`, золотыми рамками конкурсов из `pzdc/frames/` и лоадером ожидания.

**Architecture:** Ассеты копируются в `app/static/img/`. Тёмная тема и рамка-фон `frame_card.svg` — в `app.css` и `team/base.html`; сцена экрана — в `screen.css` с `frame_wide_16x9.svg` как фоном `.stage`. Лоадер выносится в общий `_loader.html` и `loader.css`, подключаемые обеими базовыми вёрстками. Пульт, домен, маршруты и JS не меняются.

**Tech Stack:** Python 3.9, FastAPI/Jinja2, CSS, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-15-space-theme-design.md`

## Global Constraints

- Пульт (`app/templates/master/*`, `app/static/master.css`) остаётся светлым: `data-bs-theme="light"`.
- Никаких внешних URL в HTML/CSS — тест `test_no_external_assets` должен проходить.
- Локальные ассеты: `/static/img/space-bg.svg`, `/static/img/frame_card.svg`, `/static/img/frame_wide_16x9.svg`, `/static/img/rocket_with_trail.svg`, `/static/img/loading_word.svg`.
- Сохраняются CSS-селекторы и значения под тестами: `.task-layout*` (включая `minmax(0, 1.1fr) minmax(0, 1fr)`, `minmax(10rem, 18rem) minmax(0, 1fr)`, три `minmax(` в `.task-layout-photo.task-layout-text`, `@media (max-width: 60rem)` с `grid-template-columns: minmax(0, 1fr);` и `max-height: 14rem;`), `.task-text .note` без `max-height`/`overflow`, `.quiz-row` (`grid-template-columns: 2.5rem repeat(5, minmax(6rem, 1fr));`), `.quiz-category` (`writing-mode: vertical-rl;`, `rotate(180deg)`, `overflow: hidden;`), `.quiz-cell` (`text-align: center;`), экранные `[data-scene="quiz"] .quiz-row` (`grid-template-columns: 3.2rem repeat(5, minmax(9rem, 1fr));`), `.quiz-category`, медиа вопроса (`max-height: 62vh;`, `max-width: 88vw;`), `[data-quiz-media="yes"] .quiz-question-screen` (`font-size: 2.4rem;`).
- `.task-hero` в `app.css` отсутствует.
- Вращение лоадера — против часовой стрелки: `transform: rotate(-360deg)`, при `prefers-reduced-motion: reduce` отключается.
- Проверки: `uv run pytest -q`, `uv run ruff check .`.

## Review Focus

- Узкий экран команды с доской «Свояка»: сетка не должна вылезать за рамку — `.quiz-grid` прокручивается по горизонтали.
- Экран в фазах `idle`/`collect`/`review`: лоадер виден, `.scene-message` скрыт; в `rules`/`results`/`final` сообщение/доска видны, лоадер скрыт.
- Пауза у команды: лоадер заменяет сообщение, но текст «Пауза» остаётся видимым под надписью «Загрузка».
- Пульт не затронут тёмной темой и остаётся `data-bs-theme="light"`.
- Все пять ассетов отдаются локально по `/static/img/...`, `loader.css` не содержит внешних URL и входит в проверку `test_no_external_assets`.

---

### Task 1: Ассеты и тёмная космическая тема команд

**Files:**
- Create: `app/static/img/space-bg.svg` (copy of `pzdc/дЃ≠.svg`)
- Create: `app/static/img/frame_card.svg` (copy of `pzdc/frames/frame_card.svg`)
- Create: `app/static/img/frame_wide_16x9.svg` (copy of `pzdc/frames/frame_wide_16x9.svg`)
- Modify: `app/templates/team/base.html`
- Modify: `app/static/app.css`
- Modify: `tests/test_theme.py`
- Test: `tests/test_space_theme.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `team/base.html` содержит `<section class="team-card frame-card">` внутри `<main>`; `body.team` использует `/static/img/space-bg.svg`; `.frame-card` использует `/static/img/frame_card.svg`; dark-тема команд через `data-bs-theme="dark"`.

- [ ] **Step 1: Написать падающие тесты**

В `tests/test_theme.py` заменить проверку команды на тёмную:
```python
async def test_light_theme_on_master_and_team(master_client, client, seeded_event):
    master = await master_client.get("/master")
    assert 'data-bs-theme="light"' in master.text
    assert "/static/vendor/bootstrap/bootstrap.min.css" in master.text
    team = await client.get(f"/team/{seeded_event['teams'][0].id}")
    assert 'data-bs-theme="dark"' in team.text
```

Создать `tests/test_space_theme.py`:
```python
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


async def test_team_page_wraps_contest_in_frame_card(client, seeded_open):
    team = seeded_open["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert 'class="team-card frame-card"' in page.text


def test_team_css_uses_space_background_and_card_frame():
    css = (ROOT / "app/static/app.css").read_text(encoding="utf-8")
    assert 'url("/static/img/space-bg.svg")' in css
    assert 'url("/static/img/frame_card.svg")' in css
    quiz_grid = css.split(".quiz-grid {", 1)[1].split("}", 1)[0]
    assert "overflow-x: auto;" in quiz_grid


async def test_space_and_frame_assets_are_served(client):
    for name in ("space-bg.svg", "frame_card.svg", "frame_wide_16x9.svg"):
        response = await client.get(f"/static/img/{name}")
        assert response.status_code == 200
        assert len(response.content) > 100
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_theme.py tests/test_space_theme.py -q`
Expected: FAIL — команда отдаёт `light`, нет `team-card frame-card`, нет файлов ассетов.

- [ ] **Step 3: Скопировать ассеты**

Скопировать `space-bg.svg` из единственного SVG в корне `pzdc` (не `orion_animation_smooth.svg`), а `frame_card.svg` и `frame_wide_16x9.svg` — из `pzdc/frames/` в `app/static/img/`.

- [ ] **Step 4: Обновить `team/base.html`**

- `<html lang="ru" data-bs-theme="dark">`.
- `<body class="team" data-version="{{ version or '' }}">` (убрать `bg-body-tertiary`).
- Подключить `app.css` как раньше; блок контента обернуть:
```html
<main class="container py-4">
  <section class="team-card frame-card">
    {% block content %}{% endblock %}
  </section>
</main>
```

- [ ] **Step 5: Переписать `app/static/app.css` под тёмную космическую тему**

Ввести переменные в `:root`:
```css
:root {
  --accent: #f4b942;
  --gold: #f4b942;
  --gold-soft: #ffe29a;
  --ink: #f4f1e8;
  --muted: #b8b3c7;
  --panel: rgba(12, 10, 28, .72);
  --panel-strong: rgba(8, 6, 20, .86);
  --panel-border: rgba(244, 185, 66, .32);
}
```
`body.team` получает фон с вуалью:
```css
body.team {
  min-height: 100vh;
  color: var(--ink);
  background:
    linear-gradient(rgba(7, 5, 18, .58), rgba(7, 5, 18, .76)),
    url("/static/img/space-bg.svg") center / cover fixed no-repeat;
}
```
`.team-head` — тёмная полупрозрачная полоса с золотой нижней границей и светлым именем. `.team-card` — `max-width: 64rem; margin: 0 auto; min-height: 24rem;`; `.frame-card` — `background: url("/static/img/frame_card.svg") center / 100% 100% no-repeat; padding: clamp(1.75rem, 5vw, 3.25rem);`.

Остальные правила перекрасить, не меняя зафиксированные тестами блоки:
- `.contest-title`, `.timer` — светлый/золотой текст, `.timer.over` — красный.
- `.note`, `.counter` — `var(--muted)`.
- `.statement`, `.option`, `.quiz-question`, `.answer-text`, `.quiz-cell` — тёмная панель `var(--panel)` с границей `var(--panel-border)`, светлый текст.
- `.statement:has(input:checked)`, `.option:has(input:checked)` — золотая граница и золотое свечение/подсветка.
- `.answer-right` — тёмно-зелёная полупрозрачная панель/граница; `.answer-wrong` — тёмно-красная.
- `.hint`, `.hint-take`, `.task-image`, `.portrait`, `.question-media img/video` — тёмная/золотая обводка и свечение; `.hint-cost` золотой.
- `.finish`, `.buzz` — золотая заливка/градиент, тёмный текст; `.done`, `.answer-reference` — золотой/зелёный.
- `.quiz-grid` — `overflow-x: auto;`; сохранить точные правила `.quiz-row`, `.quiz-category`, `.quiz-cell`, `.quiz-cell.closed`, `.quiz-cell:disabled`, `@keyframes quiz-steal-flash`, `.quiz[data-flash="steal"]`.
- Все `.task-layout*`, `.task-photo`, `.task-text`, `.task-text .note`, `@media (max-width: 60rem)` сохранить с теми же значениями (только при необходимости добавить цвета, не трогая проверяемые свойства).
- `.task-hero` не добавлять.

- [ ] **Step 6: Прогнать тесты**

Run: `uv run pytest tests/test_theme.py tests/test_space_theme.py tests/test_team_answers.py tests/test_quiz_flow.py -q`
Expected: PASS (включая CSS-проверки раскладок).

- [ ] **Step 7: Коммит задачи**

```bash
git add app/static/img app/templates/team/base.html app/static/app.css tests/test_theme.py tests/test_space_theme.py
git commit -m "feat: тёмная космическая тема страниц команд"
```

---

### Task 2: Экран — космический фон и рамка 16:9

**Files:**
- Modify: `app/templates/screen/base.html`
- Modify: `app/static/screen.css`
- Test: `tests/test_space_theme.py`

**Interfaces:**
- Consumes: `/static/img/space-bg.svg`, `/static/img/frame_wide_16x9.svg` из Task 1.
- Produces: `<main class="stage frame-wide">`; `.screen` использует фон `space-bg.svg`; `.stage.frame-wide` использует `frame_wide_16x9.svg`.

- [ ] **Step 1: Дописать падающие тесты**

Добавить в `tests/test_space_theme.py`:
```python
async def test_screen_uses_space_background_and_wide_frame(client, seeded_open):
    page = await client.get("/screen")
    assert page.status_code == 200
    assert 'class="stage frame-wide"' in page.text


def test_screen_css_uses_space_background_and_wide_frame():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    assert 'url("/static/img/space-bg.svg")' in css
    assert 'url("/static/img/frame_wide_16x9.svg")' in css
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_space_theme.py -q`
Expected: FAIL — у `.stage` нет класса `frame-wide`, в `screen.css` нет ассетов.

- [ ] **Step 3: Обновить шаблон экрана**

В `app/templates/screen/base.html` заменить `<main class="stage">` на `<main class="stage frame-wide">`. Структуру и `data-*` не менять.

- [ ] **Step 4: Перекрасить `app/static/screen.css`**

- `.screen`: фон `linear-gradient(rgba(7,5,18,.45), rgba(7,5,18,.68)), url("/static/img/space-bg.svg") center / cover no-repeat;` и цвет `#f4f1e8`.
- `.stage.frame-wide`: `background: url("/static/img/frame_wide_16x9.svg") center / 100% 100% no-repeat;`; внутренние отступы увеличить под рамку (`padding: clamp(3.25rem, 7vh, 5.5rem) clamp(4rem, 8vw, 7rem);`).
- `.brand`, `.scene-title`, `.scene-message` — золотой/тёплый светлый текст с мягким свечением; `.scene-title` не ломает текущие размеры.
- `.slide`, `.video-screen video`, `.question-media img/video` — золотистая граница и свечение.
- `.board` — тёмная полупрозрачная подложка, золотые цифры; таблица остаётся читаемой.
- Клетки `[data-scene="quiz"] .quiz-cell` — тёмная панель, золотая граница/цифры; `.closed` — приглушённые.
- `.quiz-question-screen`, `.video-question`, `.video-reference`, `.quiz-status`, `.voice-text` — светлый/золотой/приглушённый.
- `.unlock` — золотая заливка, тёмный текст.
- Сохранить без изменений проверяемые правила: `[data-scene="quiz"] .quiz-row`, `[data-scene="quiz"] .quiz-category`, `[data-scene="quiz"][data-quiz-stage="question"] .question-media img/video` (`max-height: 62vh; max-width: 88vw;`), `[data-scene="quiz"][data-quiz-media="yes"] .quiz-question-screen` (`font-size: 2.4rem;`), а также все правила видимости сцен. `screen.js` не менять.

- [ ] **Step 5: Прогнать тесты**

Run: `uv run pytest tests/test_space_theme.py tests/test_screen.py tests/test_quiz_flow.py tests/test_video.py -q`
Expected: PASS.

- [ ] **Step 6: Коммит задачи**

```bash
git add app/templates/screen/base.html app/static/screen.css tests/test_space_theme.py
git commit -m "feat: космический фон и рамка на экране"
```

---

### Task 3: Лоадер ожидания

**Files:**
- Create: `app/templates/_loader.html`
- Create: `app/static/loader.css`
- Create: `app/static/img/rocket_with_trail.svg` (copy of `pzdc/loader/rocket_with_trail.svg`)
- Create: `app/static/img/loading_word.svg` (copy of `pzdc/loader/loading_word.svg`)
- Modify: `app/templates/team/base.html`
- Modify: `app/templates/team/wait.html`
- Modify: `app/templates/team/video_answer.html`
- Modify: `app/templates/screen/base.html`
- Modify: `app/static/screen.css`
- Modify: `tests/test_offline_assets.py`
- Test: `tests/test_space_theme.py`

**Interfaces:**
- Consumes: layout `frame-card` из Task 1, `stage frame-wide` из Task 2.
- Produces: партиал `_loader.html` (ожидает необязательную переменную `loader_text`); `.loader`, `.loader-rocket`, `.loader-word`, `.loader-message` в `loader.css`; CSS-фазы экрана показывают `.loader` для `idle`/`collect`/`review`.

- [ ] **Step 1: Дописать падающие тесты**

В `tests/test_offline_assets.py` добавить `ROOT / "app/static/loader.css"` в список `paths`.

В `tests/test_space_theme.py` добавить:
```python
async def test_team_wait_page_shows_loader(client, seeded_event):
    team = seeded_event["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert 'data-role="loader"' in page.text
    assert "/static/img/rocket_with_trail.svg" in page.text
    assert "/static/img/loading_word.svg" in page.text
    assert "Ждём начала олимпиады" in page.text


async def test_closed_video_answers_show_loader(client, seeded_video):
    team = seeded_video["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert 'data-role="loader"' in page.text
    assert "Смотрим видео" in page.text


async def test_screen_has_loader_markup(client, seeded_open):
    page = await client.get("/screen")
    assert 'data-role="loader"' in page.text
    assert 'href="/static/loader.css"' in page.text


def test_loader_css_rotates_rocket_counterclockwise():
    css = (ROOT / "app/static/loader.css").read_text(encoding="utf-8")
    assert "rotate(-360deg)" in css
    assert "prefers-reduced-motion: reduce" in css


def test_screen_css_shows_loader_in_waiting_phases():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    assert '[data-phase="idle"] .loader' in css
    assert '[data-phase="collect"] .loader' in css
    assert '[data-phase="review"] .loader' in css
    assert '[data-phase="rules"] .scene-message' in css
    assert '[data-phase="collect"] .scene-message' not in css
    assert '[data-phase="review"] .scene-message' not in css


async def test_loader_assets_are_served(client):
    for name in ("rocket_with_trail.svg", "loading_word.svg"):
        response = await client.get(f"/static/img/{name}")
        assert response.status_code == 200
        assert len(response.content) > 100
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_space_theme.py tests/test_offline_assets.py -q`
Expected: FAIL — нет `_loader.html`, `loader.css`, ассетов, лоадер не выводится.

- [ ] **Step 3: Скопировать ассеты лоадера**

Скопировать `pzdc/loader/rocket_with_trail.svg` и `pzdc/loader/loading_word.svg` в `app/static/img/` под теми же именами.

- [ ] **Step 4: Создать `_loader.html` и `loader.css`**

`app/templates/_loader.html`:
```html
<div class="loader" data-role="loader" role="status" aria-live="polite">
  <img class="loader-rocket" src="/static/img/rocket_with_trail.svg" alt="">
  <img class="loader-word" src="/static/img/loading_word.svg" alt="Загрузка">
  {% if loader_text is defined and loader_text %}<p class="loader-message">{{ loader_text }}</p>{% endif %}
</div>
```

`app/static/loader.css`: `.loader` — центрированный flex-столбец с зазором; `.loader-rocket` — ширина `clamp(8rem, 22vh, 13rem)`, `animation: loader-spin 2.4s linear infinite;`; `.loader-word` — ширина `clamp(11rem, 30vh, 18rem)`; `.loader-message` — приглушённый текст по центру; `@keyframes loader-spin { to { transform: rotate(-360deg); } }`; при `@media (prefers-reduced-motion: reduce)` у `.loader-rocket` `animation: none;`.

- [ ] **Step 5: Подключить лоадер**

- В `team/base.html` и `screen/base.html` добавить `<link rel="stylesheet" href="/static/loader.css">` после основного CSS.
- `team/wait.html`: заменить `<div class="center">{{ message }}</div>` на `<div class="center">{% set loader_text = message %}{% include "_loader.html" %}</div>`.
- `team/video_answer.html`: в ветке `{% if not answers_open %}` заменить `.center` на `<div class="center">{% set loader_text = "Смотрим видео — ответы откроются одновременно" %}{% include "_loader.html" %}</div>`.
- `screen/base.html`: внутри `<main class="stage frame-wide">` после бренда/заголовка/сообщения добавить `{% include "_loader.html" %}` (без `loader_text`).
- `screen.css`: скрыть `.screen .loader { display: none; }`, показать в фазах:
```css
[data-phase="idle"] .loader,
[data-phase="collect"] .loader,
[data-phase="review"] .loader { display: flex; }
```
и убрать `idle`/`collect`/`review` из правила показа `.scene-message` (там остаётся только `rules` и прежние `results`/`round_results`/`final`).

- [ ] **Step 6: Прогнать тесты**

Run: `uv run pytest tests/test_space_theme.py tests/test_offline_assets.py tests/test_team_c1.py tests/test_video.py -q`
Expected: PASS; тест паузы (`test_pause_hides_task_and_resume_returns_it`) тоже проходит.

- [ ] **Step 7: Коммит задачи**

```bash
git add app/templates/_loader.html app/static/loader.css app/static/img/rocket_with_trail.svg app/static/img/loading_word.svg app/templates/team/base.html app/templates/team/wait.html app/templates/team/video_answer.html app/templates/screen/base.html app/static/screen.css tests/test_offline_assets.py tests/test_space_theme.py
git commit -m "feat: лоадер ожидания на страницах команд и экране"
```

---

### Финальная проверка

- [ ] **Step 1: Полный прогон**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты PASS, ruff без ошибок.
