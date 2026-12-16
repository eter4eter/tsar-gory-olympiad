from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


async def test_bootstrap_is_vendored_and_served(client):
    response = await client.get("/static/vendor/bootstrap/bootstrap.min.css")
    assert response.status_code == 200
    assert len(response.content) > 100_000


def test_no_external_assets():
    paths = list(ROOT.glob("app/templates/**/*.html"))
    paths += [
        ROOT / "app/static/app.css",
        ROOT / "app/static/master.css",
        ROOT / "app/static/screen.css",
        ROOT / "app/static/scene.css",
        ROOT / "app/static/quiz.css",
        ROOT / "app/static/loader.css",
        ROOT / "app/static/audio.css",
    ]
    offenders = [
        str(path)
        for path in paths
        if "http://" in path.read_text(encoding="utf-8")
        or "https://" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []
