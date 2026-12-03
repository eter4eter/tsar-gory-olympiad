import pytest

from app.domain.scoring import score_multi_choice3, score_single_choice


@pytest.mark.parametrize(
    "selected,expected",
    [
        (["a", "b", "c"], 3),
        (["a", "b", "x"], 2),
        (["a", "x", "y"], -1),
        (["x", "y", "z"], -3),
        ([], -3),
        (["a"], 1),
        (["a", "b"], 2),
    ],
)
def test_multi_choice3(selected, expected):
    assert score_multi_choice3(selected, ["a", "b", "c"]) == expected


def test_multi_choice3_rejects_four():
    with pytest.raises(ValueError):
        score_multi_choice3(["a", "b", "c", "d"], ["a", "b", "c"])


def test_single_choice():
    assert score_single_choice("i3", "i3") == 4
    assert score_single_choice("i1", "i3") == 0
    assert score_single_choice(None, "i3") == 0
