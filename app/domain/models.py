from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    id: str
    name: str
    date: str


@dataclass(frozen=True)
class Team:
    id: str
    event_id: str
    name: str
    faculty: str
    color: str
    position: int
    machine_ip: str | None


@dataclass(frozen=True)
class Contest:
    id: str
    event_id: str
    round_no: int
    order_no: int
    kind: str
    title: str
    work_seconds: int | None
    contest_seconds: int | None
    rubric: dict
    payload: dict


@dataclass(frozen=True)
class Task:
    id: str
    contest_id: str
    no: int
    payload: dict
    answer: dict
