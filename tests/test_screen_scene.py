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
