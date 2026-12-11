async def test_light_theme_on_master_and_team(master_client, client, seeded_event):
    master = await master_client.get("/master")
    assert 'data-bs-theme="light"' in master.text
    assert "/static/vendor/bootstrap/bootstrap.min.css" in master.text
    team = await client.get(f"/team/{seeded_event['teams'][0].id}")
    assert 'data-bs-theme="light"' in team.text
