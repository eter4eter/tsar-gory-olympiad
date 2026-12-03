from app.domain.timer import deadline, is_over, remaining


def test_remaining_counts_down_and_clamps():
    assert remaining(1000.0, 970.0) == 30
    assert remaining(1000.0, 1000.5) == 0
    assert remaining(None, 5.0) == 0


def test_is_over():
    assert is_over(1000.0, 1001.0) is True
    assert is_over(1000.0, 999.0) is False
    assert is_over(None, 999.0) is False


def test_deadline_arithmetic():
    assert deadline(100.0, 120) == 220.0
