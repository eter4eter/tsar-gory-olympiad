from app.domain.standings import standings


def test_standings_sort_and_tie_break():
    result = standings(["t1", "t2", "t3"], {"t1": 10, "t2": 10, "t3": 4})
    assert [(s.team_id, s.place) for s in result] == [("t1", 1), ("t2", 2), ("t3", 3)]
