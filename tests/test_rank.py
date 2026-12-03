from app.domain.rank import quiz_points


def test_places_eight_teams():
    raw = {f"t{i}": 100 - i for i in range(1, 9)}
    assert list(quiz_points(raw).values()) == [8, 7, 6, 5, 4, 3, 2, 1]


def test_four_teams_use_top_rows():
    raw = {"a": 40, "b": 30, "c": 20, "d": 10}
    assert quiz_points(raw) == {"a": 8, "b": 7, "c": 6, "d": 5}


def test_tie_shares_place_and_skips_next():
    raw = {"a": 50, "b": 40, "c": 40, "d": 10}
    # места 1, 2, 2, 4 → баллы таблицы 8, 7, 7, 5 (четвёртая строка таблицы)
    assert quiz_points(raw) == {"a": 8, "b": 7, "c": 7, "d": 5}


def test_negative_gets_zero_and_no_row():
    raw = {"a": 50, "b": 40, "c": -10, "d": -20}
    assert quiz_points(raw) == {"a": 8, "b": 7, "c": 0, "d": 0}


def test_all_negative():
    assert quiz_points({"a": -1, "b": -2}) == {"a": 0, "b": 0}
