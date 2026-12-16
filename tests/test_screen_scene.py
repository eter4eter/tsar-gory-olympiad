import re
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
    assert '/static/scene.css' in page.text
    for index, (obj, label) in enumerate(ORBIT_ITEMS):
        assert f'data-orbit-index="{index}"' in page.text
        assert f'data-object="{obj}"' in page.text
        assert label in page.text
    assert '/static/img/scene/mountain.svg' in page.text
    assert '/static/img/scene/crown.svg' in page.text
    assert '/static/img/scene/orbit_reference.svg' in page.text
    assert '/static/img/scene/olimpiada_text_clean_vector.svg' in page.text
    assert page.text.find('class="main-title"') < page.text.find('class="main-orbit"')
    blocks = re.findall(r'<div class="orbit-item"[^>]*>.*?</div>', page.text, re.DOTALL)
    assert len(blocks) == len(ORBIT_ITEMS)
    for block, (obj, _) in zip(blocks, ORBIT_ITEMS):
        assert f'data-object="{obj}"' in block
        label_pos = block.find('class="orbit-label"')
        image_pos = block.find('class="orbit-image"')
        assert label_pos != -1 and image_pos != -1
        assert label_pos < image_pos


async def test_main_scene_assets_are_served(client):
    names = [
        "scene/mountain.svg",
        "scene/crown.svg",
        "scene/orbit_reference.svg",
        "scene/olimpiada_text_clean_vector.svg",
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
    css = (ROOT / "app/static/scene.css").read_text(encoding="utf-8")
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
    css = (ROOT / "app/static/scene.css").read_text(encoding="utf-8")
    item = css.split(".orbit-item {", 1)[1].split("}", 1)[0]
    assert "will-change: transform;" in item


def test_screen_css_shows_intro_main_scene():
    css = (ROOT / "app/static/scene.css").read_text(encoding="utf-8")
    assert '[data-main-scene="intro"] .main-scene { display: block; }' in css
    assert '[data-main-scene="contest"] .main-scene { display: block; }' in css


def test_screen_css_shows_timer_over_contest_main_scene():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    block = css.split('[data-phase="work"][data-main-scene="contest"] .timer {', 1)[1]
    rule = block.split("}", 1)[0]
    assert "display: block;" in rule
    assert "position: fixed;" in rule
    assert "z-index: 12;" in rule


def test_contest_scene_hides_title_in_top_left_corner():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    rule = css.split('[data-main-scene="contest"] .scene-title {', 1)[1]
    assert "display: none;" in rule.split("}", 1)[0]


def test_contest_scene_hides_description_in_top_left_corner():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    assert '[data-main-scene="intro"] .scene-description' in css
    rule = css.split('[data-main-scene="contest"] .scene-description {', 1)[1]
    assert "display: none;" in rule.split("}", 1)[0]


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


def test_orbit_label_css_is_sized_above_object():
    css = (ROOT / "app/static/scene.css").read_text(encoding="utf-8")
    label = css.split(".orbit-label {", 1)[1].split("}", 1)[0]
    assert "height: 3vw;" in label
    assert "margin-bottom:" in label
    image = css.split(".orbit-image {", 1)[1].split("}", 1)[0]
    assert "width: 8vw;" in image


def test_orbit_label_gets_filled_background_on_approach():
    css = (ROOT / "app/static/scene.css").read_text(encoding="utf-8")
    rule = css.split(".orbit-item.is-near .orbit-label {", 1)[1].split("}", 1)[0]
    assert "background:" in rule
    assert "clip-path:" in rule
    for path in ("app/static/screen.js", "app/static/team-scene.js"):
        js = (ROOT / path).read_text(encoding="utf-8")
        assert "classList.toggle('is-near', front)" in js


def test_main_title_is_centered_at_top_behind_orbit():
    css = (ROOT / "app/static/scene.css").read_text(encoding="utf-8")
    title = css.split(".main-title {", 1)[1].split("}", 1)[0]
    orbit = css.split(".main-orbit {", 1)[1].split("}", 1)[0]
    assert "top:" in title
    assert "left: 50%;" in title
    assert "translateX(-50%)" in title
    assert "z-index: 1;" in title
    assert "z-index: 2;" in orbit


def test_mountain_is_behind_orbit_and_touches_screen_bottom():
    css = (ROOT / "app/static/scene.css").read_text(encoding="utf-8")
    mountain = css.split(".main-mountain {", 1)[1].split("}", 1)[0]
    orbit = css.split(".main-orbit {", 1)[1].split("}", 1)[0]
    assert "z-index: 1;" in mountain
    assert "z-index: 2;" in orbit
    assert "bottom: -" in mountain
    assert "z-index: 3;" in css.split(".orbit-item {", 1)[1].split("}", 1)[0]


def test_orbit_geometry_uses_rendered_ring_rect():
    js = (ROOT / "app/static/screen.js").read_text(encoding="utf-8")
    geometry = js.split("function orbitGeometry() {", 1)[1].split(
        "function renderOrbit", 1
    )[0]
    assert "orbitRing.getBoundingClientRect()" in geometry
    assert "ringRect.width * ORBIT_RING_RX" in geometry
    assert "ringRect.height * ORBIT_RING_RY" in geometry


def test_orbit_loop_stops_and_pause_covers_media():
    js = (ROOT / "app/static/screen.js").read_text(encoding="utf-8")
    assert "cancelAnimationFrame(orbitFrame)" in js
    pause = js.split("function pauseSceneMedia() {", 1)[1].split(
        "function startIntro", 1
    )[0]
    assert "videoEl.pause()" in pause
    assert "quizMedia.querySelectorAll('video')" in pause
    sync = js.split("function syncMainScene() {", 1)[1].split(
        "window.addEventListener", 1
    )[0]
    assert "pauseSceneMedia();" in sync
    assert "stopOrbit();" in sync


def test_contest_intro_guards_live_transition():
    js = (ROOT / "app/static/screen.js").read_text(encoding="utf-8")
    assert "function apply(state, initial = false)" in js
    assert "const prevPhase = body.dataset.phase;" in js
    assert "prevPhase !== 'work'" in js
    assert "state.phase === 'work'" in js
    assert "!initial && !reducedMotion" in js
    assert "apply(JSON.parse(initial.textContent), true)" in js
    intro = js.split("function startIntro(kind, animate = true) {", 1)[1].split(
        "function finishIntro", 1
    )[0]
    assert "if (reducedMotion && !persistent) return;" in intro
    assert "body.dataset.mainScene = 'intro';" in intro
    finish = js.split("function finishIntro() {", 1)[1].split(
        "function holdContestScene", 1
    )[0]
    assert "delete body.dataset.mainScene;" in finish
    assert "videoEl.play()" in finish


def test_contest_scene_holds_planet_until_end_and_resumes_orbit():
    js = (ROOT / "app/static/screen.js").read_text(encoding="utf-8")
    assert "const CONTEST_SCENE_KINDS = ['multi_choice3', 'free_text', 'single_choice'];" in js
    assert "const INTRO_SHRINK_MS = 700;" in js
    assert "let orbitOffsetMs = 0;" in js
    assert "function setOrbitPhase(now, base) {" in js
    assert "function holdContestScene() {" in js
    assert "function startShrink() {" in js
    assert "function finishShrink() {" in js
    hold = js.split("function holdContestScene() {", 1)[1].split(
        "function startShrink", 1
    )[0]
    assert "intro.held = true;" in hold
    assert "body.dataset.mainScene = 'contest';" in hold
    assert "stopOrbit();" in hold
    shrink = js.split("function startShrink() {", 1)[1].split(
        "function finishShrink", 1
    )[0]
    assert "mode: 'out'" in shrink
    assert "body.dataset.mainScene = 'contest';" in shrink
    assert "setTimeout(finishShrink, INTRO_SHRINK_MS)" in shrink
    finish = js.split("function finishShrink() {", 1)[1].split(
        "function mainSceneActive", 1
    )[0]
    assert "setOrbitPhase(now, intro.toBase);" in finish
    assert "delete body.dataset.mainScene;" in finish
    assert "startOrbit();" in finish
    apply = js.split("function apply(state, initial = false)", 1)[1].split(
        "const initial = document.getElementById", 1
    )[0]
    assert "CONTEST_SCENE_KINDS.includes(state.contest.kind)" in apply
    assert "startIntro(state.contest.kind, !initial);" in apply
    assert "prevPhase === 'work' && intro && intro.persistent" in apply
    assert "startShrink();" in apply
