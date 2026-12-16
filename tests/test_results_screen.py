from pathlib import Path

from app.store.play import load_run
from app.web.views import snapshot

ROOT = Path(__file__).resolve().parents[1]

ROCKETS = [
    "/static/img/rockets/ship_team1_blue.svg",
    "/static/img/rockets/ship_team2_cyan.svg",
    "/static/img/rockets/ship_team3_magenta.svg",
    "/static/img/rockets/ship_team4_violet.svg",
    "/static/img/rockets/ship_team5_teal.svg",
    "/static/img/rockets/ship_team6_yellow.svg",
    "/static/img/rockets/ship_team7_orange.svg",
    "/static/img/rockets/ship_team8_pink.svg",
]


def test_standings_bind_rockets_to_teams(conn, seeded_full):
    run = load_run(conn, seeded_full["run"].id)
    board = snapshot(conn, run, "screen")["board"]
    expected = {
        team.id: ROCKETS[index] for index, team in enumerate(seeded_full["teams"])
    }
    assert {row["team_id"]: row["rocket"] for row in board["standings"]} == expected


async def test_results_assets_are_served(client):
    paths = [
        "/static/img/results/back.svg",
        "/static/img/golden_flight_path.svg",
        "/static/img/scene/mountain.svg",
        "/static/img/crystal_orbit_talking.svg",
        "/static/img/rockets/ship_team1_blue.svg",
        "/static/img/results/frame_titlebar.svg",
        "/static/img/results/frame_portrait.svg",
        "/static/img/results/frame_card.svg",
        "/static/img/results/frame_wide_16x9.svg",
    ]
    for path in paths:
        response = await client.get(path)
        assert response.status_code == 200
        assert len(response.content) > 100


async def test_results_screen_renders_rating_orion_mountain_path_and_rockets(
    master_client, client, seeded_full
):
    await master_client.post("/master/scene", data={"phase": "results"}, follow_redirects=False)
    page = await client.get("/screen")
    html = page.text
    assert page.status_code == 200
    assert 'data-role="results"' in html
    assert ">Результаты<" in html
    assert (
        'class="results-orion-image" src="/static/img/crystal_orbit_talking.svg"' in html
    )
    assert "/static/img/orion_yellow.svg" not in html
    assert "/static/img/scene/mountain.svg" in html
    assert "/static/img/golden_flight_path.svg" in html
    assert html.count('class="results-rocket"') == 8
    assert html.count('class="results-row"') == 8
    assert '<span class="results-place">1</span>' in html
    assert '<span class="results-name">Команда 5</span>' in html
    assert '<span class="results-rocket-name">Команда 5</span>' in html
    assert "/static/img/rockets/ship_team5_teal.svg" in html


def test_results_css_uses_background_and_eight_rocket_points():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    assert 'url("/static/img/results/back.svg")' in css
    for phase in ("results", "round_results", "final"):
        assert f'[data-phase="{phase}"] .stage' in css
    for frame in ("frame_titlebar", "frame_portrait", "frame_card", "frame_wide_16x9"):
        assert f'url("/static/img/results/{frame}.svg")' in css
    for rank in range(1, 9):
        assert f'.results-rocket[data-rank="{rank}"]' in css


def test_results_background_stretches_and_mountain_reaches_frame_bottom():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    assert "background-size: 100% 100%;" in css
    visual = css.split(".results-visual {", 1)[1].split("}", 1)[0]
    assert "overflow: visible;" in visual
    assert visual.split("padding:", 1)[1].split(";", 1)[0].strip().endswith(" 0")
    backdrop = (ROOT / "app/static/img/results/back.svg").read_text(encoding="utf-8")
    assert 'preserveAspectRatio="none"' in backdrop[:400]
