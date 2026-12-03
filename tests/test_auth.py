async def test_master_requires_pin(client):
    r = await client.get("/master", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/master/login"


async def test_wrong_pin_rejected(client):
    r = await client.post("/master/login", data={"pin": "nope"})
    assert r.status_code == 403


async def test_right_pin_grants_access(client):
    r = await client.post("/master/login", data={"pin": "2468"}, follow_redirects=False)
    assert r.status_code == 303
    assert (await client.get("/master")).status_code == 200
