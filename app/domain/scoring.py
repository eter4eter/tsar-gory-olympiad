from collections.abc import Mapping, Sequence

DEFAULT_MATRIX: dict[tuple[int, int], int] = {
    (3, 0): 3,
    (2, 1): 2,
    (1, 2): -1,
    (0, 3): -3,
}


def score_multi_choice3(
    selected: Sequence[str],
    correct: Sequence[str],
    matrix: Mapping[tuple[int, int], int] = DEFAULT_MATRIX,
) -> int:
    if len(selected) > 3:
        raise ValueError("нельзя выбрать больше трёх вариантов")
    chosen = set(selected)
    right = set(correct)
    if not chosen:
        return matrix.get((0, 0), -3)
    hits = len(chosen & right)
    misses = len(chosen - right)
    return matrix.get((hits, misses), hits - misses)


def score_single_choice(selected: str | None, correct: str, points: int = 4) -> int:
    return points if selected is not None and selected == correct else 0
