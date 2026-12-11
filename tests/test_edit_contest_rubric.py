from app.store.content import get_contest, update_contest


async def test_matrix_saved(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    response = await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "matrix-3-0": "5"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert get_contest(conn, contest.id).rubric["matrix"]["3,0"] == 5


async def test_places_saved(master_client, conn, contest_quiz):
    contest = contest_quiz
    data = {"title": contest.title}
    data |= {f"place-{i}": str(10 - i) for i in range(8)}
    await master_client.post(f"/master/contests/{contest.id}", data=data, follow_redirects=False)
    assert get_contest(conn, contest.id).rubric["places"] == list(range(10, 2, -1))


async def test_places_kept_when_form_has_no_place_fields(master_client, conn, contest_quiz):
    contest = contest_quiz
    update_contest(conn, contest.id, rubric={"places": [50, 40, 30, 20, 10, 5, 3, 1]})
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": "Свояк 2"},
        follow_redirects=False,
    )
    saved = get_contest(conn, contest.id)
    assert saved.title == "Свояк 2"
    assert saved.rubric["places"] == [50, 40, 30, 20, 10, 5, 3, 1]


async def test_matrix_kept_when_form_has_no_matrix_fields(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    update_contest(conn, contest.id, rubric={"matrix": {"3,0": 7}})
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title},
        follow_redirects=False,
    )
    assert get_contest(conn, contest.id).rubric["matrix"]["3,0"] == 7


async def test_allowed_saved(master_client, conn, seeded_event):
    contest = seeded_event["c2"]
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "allowed": "6,3,0"},
        follow_redirects=False,
    )
    assert get_contest(conn, contest.id).rubric["allowed"] == [6, 3, 0]


async def test_unknown_rubric_keys_preserved(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    update_contest(conn, contest.id, rubric={"extra": {"keep": 1}})
    await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "matrix-0-0": "-3"},
        follow_redirects=False,
    )
    assert get_contest(conn, contest.id).rubric["extra"] == {"keep": 1}


async def test_bad_matrix_cell_rejected(master_client, conn, seeded_event):
    contest = seeded_event["c1"]
    response = await master_client.post(
        f"/master/contests/{contest.id}",
        data={"title": contest.title, "matrix-0-0": "abc"},
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert get_contest(conn, contest.id).rubric == contest.rubric
