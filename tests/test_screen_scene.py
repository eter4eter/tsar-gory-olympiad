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
