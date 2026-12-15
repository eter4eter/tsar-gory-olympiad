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


async def test_team_wait_page_shows_message_without_loader(client, seeded_event):
    team = seeded_event["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert "Ждём начала олимпиады" in page.text
    assert 'data-role="loader"' not in page.text


async def test_closed_video_answers_show_message_without_loader(client, seeded_video):
    team = seeded_video["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert "Смотрим видео" in page.text
    assert 'data-role="loader"' not in page.text


async def test_team_between_contests_shows_loader(master_client, client, seeded_video):
    team = seeded_video["teams"][0]
    contest = seeded_video["contest"]
    await master_client.post(f"/master/contest/{contest.id}/close", follow_redirects=False)
    page = await client.get(f"/team/{team.id}")
    assert 'data-role="loader"' in page.text
    assert "/static/img/rocket_with_trail.svg" in page.text
    assert "/static/img/loading_word.svg" in page.text


async def test_screen_has_loader_markup(client, seeded_open):
    page = await client.get("/screen")
    assert 'data-role="loader"' in page.text
    assert 'href="/static/loader.css"' in page.text


def test_loader_css_rotates_rocket_counterclockwise():
    css = (ROOT / "app/static/loader.css").read_text(encoding="utf-8")
    assert "rotate(-360deg)" in css
    assert "prefers-reduced-motion: reduce" in css


def test_screen_css_shows_loader_only_between_contests():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    assert '[data-phase="idle"] .loader' not in css
    assert '[data-phase="collect"] .loader' in css
    assert '[data-phase="review"] .loader' in css
    assert '[data-phase="rules"] .scene-message' in css
    assert '[data-phase="collect"] .scene-message' not in css
    assert '[data-phase="review"] .scene-message' not in css


async def test_screen_idle_shows_start_poster(client, seeded_open):
    page = await client.get("/screen")
    assert 'class="start-poster"' in page.text
    assert "/static/img/olympiad-start.png" in page.text


def test_screen_css_shows_start_poster_in_idle():
    css = (ROOT / "app/static/screen.css").read_text(encoding="utf-8")
    assert "[data-phase=\"idle\"] .start-poster { display: block; }" in css


async def test_start_poster_asset_is_served(client):
    response = await client.get("/static/img/olympiad-start.png")
    assert response.status_code == 200
    assert len(response.content) > 100_000


async def test_loader_assets_are_served(client):
    for name in ("rocket_with_trail.svg", "loading_word.svg"):
        response = await client.get(f"/static/img/{name}")
        assert response.status_code == 200
        assert len(response.content) > 100


def test_frame_svgs_stretch_to_their_container():
    for name in ("frame_card.svg", "frame_wide_16x9.svg"):
        svg = (ROOT / "app/static/img" / name).read_text(encoding="utf-8")
        root_tag = svg.split("<svg", 1)[1].split(">", 1)[0]
        assert 'preserveAspectRatio="none"' in root_tag


def test_team_card_frame_uses_nine_slice_border():
    css = (ROOT / "app/static/app.css").read_text(encoding="utf-8")
    card = css.split(".frame-card {", 1)[1].split("}", 1)[0]
    assert "border-image:" in card
    assert "100% 100%" not in card


async def test_team_page_uses_full_width_frame_container(client, seeded_open):
    team = seeded_open["teams"][0]
    page = await client.get(f"/team/{team.id}")
    assert 'class="team-main"' in page.text


def test_team_card_spans_the_viewport():
    css = (ROOT / "app/static/app.css").read_text(encoding="utf-8")
    main = css.split(".team-main {", 1)[1].split("}", 1)[0]
    card = css.split(".team-card {", 1)[1].split("}", 1)[0]
    frame = css.split(".frame-card {", 1)[1].split("}", 1)[0]
    assert "width: 100%;" in main
    assert "padding: 0;" in main
    assert "width: 100%;" in card
    assert "max-width: none;" in card
    assert "--frame-border: clamp(1rem, 2.5vw, 1.75rem);" in frame


def test_task_note_is_golden_like_contest_title():
    css = (ROOT / "app/static/app.css").read_text(encoding="utf-8")
    note = css.split(".note {", 1)[1].split("}", 1)[0]
    title = css.split(".contest-title {", 1)[1].split("}", 1)[0]
    assert "color: var(--gold-soft);" in note
    assert "color: var(--gold-soft);" in title
