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
