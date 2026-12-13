from __future__ import annotations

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


def hint_count(answer: Mapping | None) -> int:
    raw = (answer or {}).get("hints") or []
    return len([index for index in raw if isinstance(index, int)])


MANUAL_RUBRICS: dict[str, list[int]] = {
    "free_text": [6, 3, 0],
    "video_question": [5, 4, 3, 2, 1, 0],
}


def manual_points(contest, value: int) -> int:
    allowed = contest.rubric.get("allowed") or MANUAL_RUBRICS.get(contest.kind, [])
    if value not in allowed:
        raise ValueError(f"недопустимая оценка {value}")
    return value
