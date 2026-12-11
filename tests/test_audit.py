async def test_audit_page_lists_reset(master_client, conn, seeded_open):
    await master_client.post("/master/run/reset", follow_redirects=False)
    page = await master_client.get("/master/audit")
    assert page.status_code == 200 and "run_reset" in page.text
