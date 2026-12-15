# Анимированная главная сцена проектора Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Пересобрать главную страницу проектора как анимированную космическую сцену (гора, корона, эллиптическая орбита с 5 объектами и подписями) и показывать её на старте и между конкурсами, а при открытии конкурса — короткую заставку с приближением нужного объекта.

**Architecture:** Разметка сцены в `screen/base.html`, статическая композиция и видимость по `body[data-phase]` в `screen.css`, движение по эллипсу через `requestAnimationFrame` в `screen.js`. Геометрия орбиты берётся из `getBoundingClientRect()` картинки `orbit_reference.svg` и видимых границ кольца (`0.468` ширины, `0.392` высоты). Заставка открытия конкурса живёт только в JS экрана и управляется переходом фазы в `work`.

**Tech Stack:** Python 3.9, FastAPI/Jinja2, CSS, vanilla JS, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-15-projector-main-scene-design.md`

## Global Constraints

- Страницы команд и пульт не меняются; лоадер между конкурсами у команд остаётся (`team/done.html`, `loader.css`).
- Все ассеты локальные: `app/static/img/scene/...` и `app/static/img/scene/labels/...`; никаких внешних URL, `test_no_external_assets` должен проходить.
- Соответствие конкурс → объект: `multi_choice3` → `lava`, `free_text` → `blue`, `video_question` → `ocean`, `single_choice` → `violet`, `quiz_board` → `black_hole`; соответствие объект → подпись: `black_hole` → `svoyak.svg`, `lava` → `believe_the_corrected.svg`, `blue` → `where_logic.svg`, `ocean` → `video_question.svg`, `violet` → `odd_one_out.svg`.
- Параметры анимации: период `48000` мс, шаг `2π/5`, масштаб `0.7` вверху и `1.3` внизу, направление — по часовой стрелке (ось Y вниз, `sin θ = +1` внизу), заставка `2500` мс, доводка угла к `π/2` за `700` мс, рост масштаба до `2.6`.
- Главная сцена видна в фазах `idle`, `collect`, `review` и во время заставки (`body[data-main-scene="intro"]`); в `rules`/`work`/`results`/`round_results`/`final` скрыта.
- Существующие CSS-селекторы и тесты сцен сохраняются (кроме удаляемых постерных/лоадерных правил проектора): медиа-правила `62vh`/`88vw`, `2.4rem`, сетка «Свояка», видимость сцен.
- Поверх главной сцены остаются `.voice-text` и `.unlock` (z-index выше 10).
- Проверки: `uv run pytest -q`, `uv run ruff check .`.

## Review Focus

- **Вьюпорт не 16:9.** Эллипс и объекты должны оставаться на видимом кольце `orbit_reference.svg`, а гора/корона — в пределах экрана; геометрия считается от `orbitRect`, а не от захардкоженных пикселей. Тест: `screen.js` содержит расчёт `rx`/`ry` через `orbitRing` и коэффициенты `0.468`/`0.392`, CSS использует `vw`/`vh`.
- **Подпись не отрывается от объекта.** Подпись лежит внутри `.orbit-item` и трансформируется вместе с обёрткой, не вращается; тест разметки проверяет, что внутри каждой обёртки есть сначала `.orbit-label`, затем `.orbit-image`, а CSS задаёт размеры подписи.
- **Остатки прежней сцены в `collect`/`review`.** После закрытия «Свояка»/видео `data-scene` может остаться; главная сцена непрозрачна, с `z-index: 10`, и всё равно видна поверх; тест CSS проверяет селекторы `collect`/`review` и `z-index: 10`, JS — паузу видео/квиз-медиа.
- **Заставка только на живом переходе в `work`.** При первичной загрузке в `work` и при `prefers-reduced-motion: reduce` заставка не показывается; тест JS проверяет обработку `initial`/предыдущей фазы, `prefers-reduced-motion` и `INTRO_MS = 2500`.
- **Сцена не крутится в фоне.** `requestAnimationFrame` запускается только для `idle`/`collect`/`review`/заставки и останавливается при уходе в другую фазу; тест JS проверяет множество `MAIN_SCENE_PHASES` и отмену кадра.

---

### Task 1: Статическая главная сцена, ассеты и фазы проектора

**Files:**
- Create: `app/static/img/scene/mountain.svg`, `crown.svg`, `orbit_reference.svg`, `black_hole.svg`, `planet_01_lava.svg`, `planet_02_blue.svg`, `planet_03_ocean.svg`, `planet_04_violet.svg` (copy from `pzdc/concurs/`)
- Create: `app/static/img/scene/labels/believe_the_corrected.svg`, `where_logic.svg`, `video_question.svg`, `odd_one_out.svg`, `svoyak.svg` (copy from `pzdc/concurs/text/`)
- Delete: `app/static/img/olympiad-start.png`
- Modify: `app/templates/screen/base.html`
- Modify: `app/static/screen.css`
- Modify: `tests/test_space_theme.py`
- Test: `tests/test_screen_scene.py`

**Interfaces:**
- Consumes: existing `screen/base.html`, `screen.css`; assets from `pzdc/concurs/`.
- Produces: DOM `.main-scene[data-role="main-scene"]` с `.main-orbit`, 5 × `.orbit-item[data-orbit-index][data-object]` (внутри `.orbit-label` и `.orbit-image`), `.main-mountain`, `.main-crown`; CSS-селекторы `[data-phase="idle"|"collect"|"review"] .main-scene { display: block; }`.

- [ ] **Step 1: Написать падающие тесты**

Создать `tests/test_screen_scene.py`:
```python
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ORBIT_ITEMS = [
    ("black_hole", "svoyak.svg"),
    ("lava", "believe_the_corrected.svg"),
    ("blue", "where_logic.svg"),
    ("ocean", "video_question.svg"),
    ("violet", "odd_one_out.svg"),
]


async def test_screen_has_main_scene_markup(client, seeded_open):
    page = await client.get("/screen")
    assert 'class="main-scene"' in page.text
    assert 'data-role="main-scene"' in page.text
    for index, (obj, label) in enumerate(ORBIT_ITEMS):
        assert f'data-orbit-index="{index}"' in page.text
        assert f'data-object="{obj}"' in page.text
        assert label in page.text
    assert '/static/img/scene/mountain.svg' in page.text
    assert '/static/img/scene/crown.svg' in page.text
    assert '/static/img/scene/orbit_reference.svg' in page.text


async def test_main_scene_assets_are_served(client):
    names = [
        "scene/mountain.svg",
        "scene/crown.svg",
        "scene/orbit_reference.svg",
        "scene/black_hole.svg",
        "scene/planet_01_lava.svg",
        "scene/planet_02_blue.svg",
        "scene/planet_03_ocean.svg",
        "scene/planet_04_violet.svg",
        "scene/labels/believe_the_corrected.svg",
        "scene/labels/where_logic.svg",
        "scene/labels/video_question.svg",
        "scene/labels/odd_one_out.svg",
        "scene/labels/svoyak.svg",
    ]
    for name in names:
        response = await client.get(f"/static/img/{name}")
        assert response.status_code == 200, name
        assert len(response.content) > 100


def test_screen_css_shows_main_scene_in_main_phases():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    assert ".main-scene {" in css
    assert "z-index: 10;" in css.split(".main-scene {", 1)[1].split("}", 1)[0]
    for phase in ("idle", "collect", "review"):
        assert f'[data-phase="{phase}"] .main-scene' in css


async def test_screen_has_no_start_poster_or_loader(client, seeded_open):
    page = await client.get("/screen")
    assert "start-poster" not in page.text
    assert 'data-role="loader"' not in page.text
    assert 'href="/static/loader.css"' not in page.text
    assert not (ROOT / "app/static/img/olympiad-start.png").exists()
```

В `tests/test_space_theme.py` удалить устаревшие тесты постера/лоадера проектора: `test_screen_has_loader_markup`, `test_screen_css_shows_loader_only_between_contests`, `test_screen_idle_shows_start_poster`, `test_screen_css_shows_start_poster_in_idle`, `test_start_poster_asset_is_served`. Оставить тесты команд, включая `test_team_between_contests_shows_loader`, `test_loader_css_rotates_rocket_counterclockwise`, `test_loader_assets_are_served`.

- [ ] **Step 2: Убедиться, что новые тесты падают**

Run: `uv run pytest tests/test_screen_scene.py -q`
Expected: FAIL — нет `.main-scene`, нет файлов сцены, в `screen.css` нет нужных правил.

- [ ] **Step 3: Скопировать ассеты**

Скопировать 8 SVG сцены из `pzdc/concurs/` в `app/static/img/scene/` и 5 SVG-подписей из `pzdc/concurs/text/` в `app/static/img/scene/labels/`. Удалить `app/static/img/olympiad-start.png`.

- [ ] **Step 4: Обновить `screen/base.html`**

Убрать `<link rel="stylesheet" href="/static/loader.css">`, `<img class="start-poster" ...>` и `{% include "_loader.html" %}`. Внутри `<main class="stage frame-wide">` первым элементом вставить сцену:
```html
<section class="main-scene" data-role="main-scene" aria-label="Главный экран олимпиады">
  <img class="main-orbit" src="/static/img/scene/orbit_reference.svg" alt="">
  <div class="orbit-item" data-orbit-index="0" data-object="black_hole">
    <img class="orbit-label" src="/static/img/scene/labels/svoyak.svg" alt="Свояк">
    <img class="orbit-image" src="/static/img/scene/black_hole.svg" alt="">
  </div>
  <div class="orbit-item" data-orbit-index="1" data-object="lava">
    <img class="orbit-label" src="/static/img/scene/labels/believe_the_corrected.svg" alt="Исправленному верить">
    <img class="orbit-image" src="/static/img/scene/planet_01_lava.svg" alt="">
  </div>
  <div class="orbit-item" data-orbit-index="2" data-object="blue">
    <img class="orbit-label" src="/static/img/scene/labels/where_logic.svg" alt="Где логика?">
    <img class="orbit-image" src="/static/img/scene/planet_02_blue.svg" alt="">
  </div>
  <div class="orbit-item" data-orbit-index="3" data-object="ocean">
    <img class="orbit-label" src="/static/img/scene/labels/video_question.svg" alt="Видео-вопрос">
    <img class="orbit-image" src="/static/img/scene/planet_03_ocean.svg" alt="">
  </div>
  <div class="orbit-item" data-orbit-index="4" data-object="violet">
    <img class="orbit-label" src="/static/img/scene/labels/odd_one_out.svg" alt="Пятый лишний">
    <img class="orbit-image" src="/static/img/scene/planet_04_violet.svg" alt="">
  </div>
  <img class="main-mountain" src="/static/img/scene/mountain.svg" alt="">
  <img class="main-crown" src="/static/img/scene/crown.svg" alt="">
</section>
```
Остальные элементы (`brand`, `scene-title`, `scene-message`, `timer`, `quiz`, `video`, `voice`, `board`) и скрипты не менять.

- [ ] **Step 5: Обновить `screen.css`**

Удалить правила `.start-poster*` и `.screen .loader*` / `[data-phase="collect"] .loader` / `[data-phase="review"] .loader`. Добавить блок главной сцены:
```css
.main-scene {
  display: none;
  position: fixed;
  inset: 0;
  z-index: 10;
  overflow: hidden;
  background:
    linear-gradient(rgba(7, 5, 18, .25), rgba(7, 5, 18, .55)),
    url("/static/img/space-bg.svg") center / cover no-repeat;
}

[data-phase="idle"] .main-scene,
[data-phase="collect"] .main-scene,
[data-phase="review"] .main-scene { display: block; }

.main-orbit {
  position: absolute;
  left: 50%;
  top: 58%;
  width: 76vw;
  transform: translate(-50%, -50%);
  z-index: 1;
  pointer-events: none;
}

.main-mountain {
  position: absolute;
  left: 50%;
  bottom: 0;
  width: 58vw;
  transform: translateX(-50%);
  z-index: 2;
  pointer-events: none;
}

.main-crown {
  position: absolute;
  left: 50%;
  bottom: calc(58vw * 409 / 1003 - 1.5vh);
  width: 12vw;
  transform: translateX(-50%);
  z-index: 2;
  pointer-events: none;
}

.orbit-item {
  position: absolute;
  left: 0;
  top: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  z-index: 1;
  will-change: transform;
  pointer-events: none;
}

.orbit-label {
  display: block;
  width: auto;
  height: 3vw;
  margin-bottom: .6vw;
}

.orbit-image {
  display: block;
  width: 8vw;
  height: auto;
}

.orbit-item[data-object="black_hole"] .orbit-image { width: 13vw; }

.voice-text { z-index: 11; }
.unlock { z-index: 12; }
```
Точные значения размеров/позиций проверить визуально в headless Chrome на 1600×900; при подгонке менять только эти значения, не трогая правила остальных сцен.

- [ ] **Step 6: Прогнать тесты**

Run: `uv run pytest tests/test_screen_scene.py tests/test_space_theme.py tests/test_screen.py tests/test_quiz_flow.py tests/test_video.py -q`
Expected: PASS.

- [ ] **Step 7: Коммит задачи**

```bash
git add app/static/img/scene app/static/img/olympiad-start.png app/templates/screen/base.html app/static/screen.css tests/test_screen_scene.py tests/test_space_theme.py
git commit -m "feat: разметка и стили главной сцены проектора"
```

---

### Task 2: Движение объектов по эллиптической орбите

**Files:**
- Modify: `app/static/screen.js`
- Modify: `app/static/screen.css`
- Test: `tests/test_screen_scene.py`

**Interfaces:**
- Consumes: `.main-scene`, `.main-orbit`, `.orbit-item[data-orbit-index][data-object]` from Task 1; `body.dataset.phase` already set by `apply(state)`.
- Produces: цикл `requestAnimationFrame`; константы `ORBIT_STEP = (Math.PI * 2) / 5`, `ORBIT_PERIOD_MS = 48000`, `ORBIT_RING_RX = 0.468`, `ORBIT_RING_RY = 0.392`, `ORBIT_SCALE_MIN = 0.7`, `ORBIT_SCALE_MAX = 1.3`, `MAIN_SCENE_PHASES = ['idle', 'collect', 'review']`; функция `renderOrbit(now)`.

- [ ] **Step 1: Дописать падающие тесты**

В `tests/test_screen_scene.py`:
```python
def test_screen_js_animates_orbit_by_ellipse():
    js = (ROOT / "app/static/screen.js").read_text(encoding="utf-8")
    assert "requestAnimationFrame" in js
    assert "(Math.PI * 2) / 5" in js
    assert "48000" in js
    assert "0.468" in js
    assert "0.392" in js
    assert "0.7" in js and "1.3" in js
    assert "Math.cos" in js and "Math.sin" in js
    assert "prefers-reduced-motion" in js
    assert "'idle', 'collect', 'review'" in js


def test_orbit_items_have_transform_layer():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    item = css.split(".orbit-item {", 1)[1].split("}", 1)[0]
    assert "will-change: transform;" in item
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_screen_scene.py::test_screen_js_animates_orbit_by_ellipse tests/test_screen_scene.py::test_orbit_items_have_transform_layer -q`
Expected: FAIL — в `screen.js` нет анимации.

- [ ] **Step 3: Реализовать анимацию в `screen.js`**

В начале IIFE (рядом с остальными `querySelector`) получить:
```js
const mainScene = document.querySelector('[data-role="main-scene"]');
const orbitRing = document.querySelector('.main-orbit');
const orbitItems = Array.from(document.querySelectorAll('.orbit-item'));
const reducedMotion =
  window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const MAIN_SCENE_PHASES = ['idle', 'collect', 'review'];
const ORBIT_STEP = (Math.PI * 2) / 5;
const ORBIT_PERIOD_MS = 48000;
const ORBIT_RING_RX = 0.468;
const ORBIT_RING_RY = 0.392;
const ORBIT_SCALE_MIN = 0.7;
const ORBIT_SCALE_MAX = 1.3;
```
Добавить функции:
- `orbitGeometry()` — если `!mainScene || !orbitRing` вернуть `null`; взять `sceneRect = mainScene.getBoundingClientRect()` и `ringRect = orbitRing.getBoundingClientRect()`; вернуть `{ cx: ringRect.left - sceneRect.left + ringRect.width / 2, cy: ringRect.top - sceneRect.top + ringRect.height / 2, rx: ringRect.width * ORBIT_RING_RX, ry: ringRect.height * ORBIT_RING_RY }`.
- `renderOrbit(now)` — для каждого item с индексом `i`:
  - угол `theta = ((now % ORBIT_PERIOD_MS) / ORBIT_PERIOD_MS) * Math.PI * 2 + i * ORBIT_STEP` (по часовой стрелке при Y вниз);
  - `x = cx + rx * Math.cos(theta)`, `y = cy + ry * Math.sin(theta)`;
  - `depth = (Math.sin(theta) + 1) / 2`; `scale = ORBIT_SCALE_MIN + (ORBIT_SCALE_MAX - ORBIT_SCALE_MIN) * depth`;
  - `item.style.transform = 'translate(' + x + 'px,' + y + 'px) translate(-50%, -50%) scale(' + scale + ')';`
  - `item.style.zIndex = Math.sin(theta) > 0 ? '3' : '1';`
- При `reducedMotion` расставить объекты один раз равномерно: `theta = Math.PI / 2 + i * ORBIT_STEP`, без `requestAnimationFrame`.
- `startOrbit()` / `stopOrbit()`: хранить `orbitFrame`; запускать `requestAnimationFrame` только если `MAIN_SCENE_PHASES.includes(body.dataset.phase)`; в цикле вызывать `renderOrbit(performance.now())` и `requestAnimationFrame`. `stopOrbit()` вызывает `cancelAnimationFrame(orbitFrame)` и обнуляет.
- В `apply(state)`: после установки `body.dataset.phase` синхронизировать цикл: если фаза в `MAIN_SCENE_PHASES` — `startOrbit()` и поставить сцену на паузу медиа; иначе `stopOrbit()`. Для медиа: функция `pauseSceneMedia()` ставит на паузу `videoEl` и все `video` внутри `[data-role="quiz-media"]`; вызывать, когда главная сцена активна; `voiceEl` не трогать.
- При `window.addEventListener('resize', ...)` перерисовать кадр (если цикл остановлен — один вызов `renderOrbit(performance.now())` для видимых объектов).

- [ ] **Step 4: Прогнать тесты**

Run: `uv run pytest tests/test_screen_scene.py tests/test_space_theme.py tests/test_screen.py tests/test_quiz_flow.py tests/test_video.py -q`
Expected: PASS.

- [ ] **Step 5: Коммит задачи**

```bash
git add app/static/screen.js app/static/screen.css tests/test_screen_scene.py
git commit -m "feat: движение объектов по орбите на главной сцене"
```

---

### Task 3: Заставка приближения объекта при открытии конкурса

**Files:**
- Modify: `app/static/screen.js`
- Modify: `app/static/screen.css`
- Test: `tests/test_screen_scene.py`

**Interfaces:**
- Consumes: `renderOrbit`, `startOrbit`, `stopOrbit`, `orbitItems` from Task 2; `body.dataset.phase`, `state.contest.kind`, `state.phase` from `apply(state)`.
- Produces: CSS `[data-main-scene="intro"] .main-scene { display: block; }`; JS-константы `INTRO_MS = 2500`, `INTRO_SETTLE_MS = 700`, `INTRO_SCALE = 2.6`, `INTRO_OBJECT_BY_KIND`; атрибут `body.dataset.mainScene = 'intro'` на время заставки.

- [ ] **Step 1: Дописать падающие тесты**

В `tests/test_screen_scene.py`:
```python
def test_screen_css_shows_intro_main_scene():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    assert '[data-main-scene="intro"] .main-scene { display: block; }' in css


def test_screen_js_has_contest_intro():
    js = (ROOT / "app/static/screen.js").read_text(encoding="utf-8")
    assert "INTRO_MS = 2500" in js
    assert "INTRO_SETTLE_MS = 700" in js
    assert "INTRO_SCALE = 2.6" in js
    assert "INTRO_OBJECT_BY_KIND" in js
    for kind, obj in (
        ("quiz_board", "black_hole"),
        ("multi_choice3", "lava"),
        ("free_text", "blue"),
        ("video_question", "ocean"),
        ("single_choice", "violet"),
    ):
        assert f"{kind}: '{obj}'" in js
    assert "dataset.mainScene" in js
    assert "Math.PI / 2" in js
    assert "initial" in js
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_screen_scene.py::test_screen_css_shows_intro_main_scene tests/test_screen_scene.py::test_screen_js_has_contest_intro -q`
Expected: FAIL.

- [ ] **Step 3: Реализовать заставку**

В `screen.css` добавить:
```css
[data-main-scene="intro"] .main-scene { display: block; }
```
В `screen.js`:
```js
const INTRO_MS = 2500;
const INTRO_SETTLE_MS = 700;
const INTRO_SCALE = 2.6;
const INTRO_OBJECT_BY_KIND = {
  quiz_board: 'black_hole',
  multi_choice3: 'lava',
  free_text: 'blue',
  video_question: 'ocean',
  single_choice: 'violet',
};
let intro = null;
let introTimer = null;
```
Логика:
- `apply(state, initial = false)` — вызывать из `initial-state` с `true`, из SSE с `false`. До смены фазы сохранить `prevPhase = body.dataset.phase`.
- При `!initial && prevPhase && prevPhase !== 'work' && state.phase === 'work' && state.contest && !reducedMotion` вызвать `startIntro(state.contest.kind)`.
- `startIntro(kind)`: найти объект `INTRO_OBJECT_BY_KIND[kind]` среди `orbitItems` по `dataset.object`; сохранить `{ item, fromAngle: текущий угол этого объекта, started: performance.now() }`; установить `body.dataset.mainScene = 'intro'`; запустить цикл (`startOrbit` должен считать сцену активной при `intro`); поставить таймер `setTimeout(finishIntro, INTRO_MS)`.
- В `renderOrbit(now)` при активном `intro` для целевого item:
  - до `INTRO_SETTLE_MS`: угол плавно (ease-out cubic) доводится от `fromAngle` до `Math.PI / 2` по кратчайшей дуге (`delta = ((target - from + Math.PI * 3) % (Math.PI * 2)) - Math.PI`); масштаб — обычный по глубине;
  - после `INTRO_SETTLE_MS`: угол = `Math.PI / 2`; `p = (elapsed - INTRO_SETTLE_MS) / (INTRO_MS - INTRO_SETTLE_MS)`; `scale = 1.3 + (INTRO_SCALE - 1.3) * p * p` (ease-in); `zIndex = 3`; позиция в нижней точке орбиты (`x = cx`, `y = cy + ry`).
  - остальные объекты продолжают обычное движение по орбите.
- `finishIntro()`: очистить `intro`/`introTimer`, удалить `body.dataset.mainScene`; если `phase === 'work'` — остановить цикл, если нет — продолжить; если `body.dataset.scene === 'video' && videoEl && videoEl.src && body.dataset.videoStage !== 'reference'` — возобновить `videoEl.play().catch(() => {})`.
- В `stopOrbit()` учитывать `intro`: сцена активна, если `MAIN_SCENE_PHASES.includes(phase) || intro`.
- При `prefers-reduced-motion` `startIntro` не вызывается, атрибут не ставится.
- `pauseSceneMedia()` вызывать при активной главной сцене или заставке; при завершении заставки в `work` видео конкурса возобновляется.

- [ ] **Step 4: Прогнать тесты**

Run: `uv run pytest tests/test_screen_scene.py tests/test_space_theme.py tests/test_screen.py tests/test_quiz_flow.py tests/test_video.py -q`
Expected: PASS.

- [ ] **Step 5: Коммит задачи**

```bash
git add app/static/screen.js app/static/screen.css tests/test_screen_scene.py
git commit -m "feat: заставка приближения объекта при открытии конкурса"
```

---

### Финальная проверка

- [ ] **Step 1: Полный прогон**

Run: `uv run pytest -q && uv run ruff check .`
Expected: все тесты PASS, ruff без ошибок.

- [ ] **Step 2: Визуальная проверка в headless Chrome на 1600×900**

Открыть `/screen` (или временный HTML с разметкой/стилями/скриптом): главная сцена заполняет экран, 5 объектов на кольце равномерно, подписи рядом, гора и корона на месте, объекты у нижнего края крупнее, заставка `work` показывает приближение нужного объекта.
