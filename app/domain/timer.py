from __future__ import annotations


def deadline(started_at: float, seconds: int) -> float:
    return started_at + seconds


def remaining(deadline_ts: float | None, now: float) -> int:
    if deadline_ts is None:
        return 0
    return max(0, round(deadline_ts - now))


def is_over(deadline_ts: float | None, now: float) -> bool:
    return deadline_ts is not None and now >= deadline_ts
