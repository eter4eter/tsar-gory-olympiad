async def test_master_error_is_html(master_client):
    response = await master_client.get("/master/contest/nope/review")
    assert response.status_code == 404
    assert "text/html" in response.headers["content-type"]
    assert "конкурс не найден" in response.text


async def test_media_error_stays_json(master_client):
    response = await master_client.post(
        "/master/media", files={"file": ("x.html", b"<script>", "text/html")}
    )
    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/json")
    assert "detail" in response.json()


async def test_team_error_stays_json(client):
    response = await client.get("/team/nope")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
