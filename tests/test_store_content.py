from app.store.content import create_contest, create_task, list_contests, list_tasks


def test_contest_and_task_roundtrip(conn, event):
    c = create_contest(
        conn,
        event.id,
        1,
        1,
        "multi_choice3",
        "Исправленному верить",
        120,
        420,
        rubric={"matrix": {"3,0": 3, "2,1": 2}},
    )
    create_task(
        conn,
        c.id,
        1,
        payload={"statements": [{"id": "s1", "text": "A"}, {"id": "s2", "text": "B"}]},
        answer={"correct": ["s1"]},
    )
    again = list_tasks(conn, c.id)[0]
    assert again.payload["statements"][1]["text"] == "B"
    assert again.answer["correct"] == ["s1"]
    assert list_contests(conn, event.id)[0].rubric["matrix"]["2,1"] == 2
