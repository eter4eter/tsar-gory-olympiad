from app.store.events import list_events


async def test_event_page_offers_creation(master_client):
    page = await master_client.get("/master/event")
    assert page.status_code == 200
    assert 'name="name"' in page.text


async def test_create_event(master_client, conn):
    response = await master_client.post(
        "/master/event",
        data={"name": "Олимпиада 2027", "date": "2027-03-01"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert [(e.name, e.date) for e in list_events(conn)] == [("Олимпиада 2027", "2027-03-01")]


async def test_second_event_rejected(master_client, seeded_event):
    response = await master_client.post(
        "/master/event",
        data={"name": "Ещё одна", "date": "2027-03-01"},
        follow_redirects=False,
    )
    assert response.status_code == 409


async def test_update_event(master_client, conn, seeded_event):
    response = await master_client.post(
        f"/master/event/{seeded_event['event'].id}",
        data={"name": "Новое имя", "date": "2026-12-21"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    updated = next(e for e in list_events(conn) if e.id == seeded_event["event"].id)
    assert (updated.name, updated.date) == ("Новое имя", "2026-12-21")


async def test_bad_date_rejected(master_client, conn):
    response = await master_client.post(
        "/master/event", data={"name": "X", "date": "31.12.2026"}, follow_redirects=False
    )
    assert response.status_code == 400
    assert list_events(conn) == []
