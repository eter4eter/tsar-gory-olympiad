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


async def test_screen_uses_space_background_and_wide_frame(client, seeded_open):
    page = await client.get("/screen")
    assert page.status_code == 200
    assert 'class="stage frame-wide"' in page.text


def test_screen_css_uses_space_background_and_wide_frame():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    assert 'url("/static/img/space-bg.svg")' in css
    assert 'url("/static/img/frame_wide_16x9.svg")' in css
