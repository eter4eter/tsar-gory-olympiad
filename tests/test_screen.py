from app.web.views import snapshot


def test_slide_index_follows_server_clock(conn, run_with_slides):
    first = snapshot(conn, run_with_slides, "screen", now=1000.0)
    second = snapshot(conn, run_with_slides, "screen", now=1025.0)
    assert (first["slides_index"], second["slides_index"]) == (0, 3)


def test_slide_index_holds_last_when_over(conn, run_with_slides):
    snap = snapshot(conn, run_with_slides, "screen", now=9999.0)
    assert snap["slides_index"] == snap["slides_count"] - 1


async def test_screen_page_renders(client, seeded_open):
    response = await client.get("/screen")
    assert response.status_code == 200
