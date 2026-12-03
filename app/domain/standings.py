from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Standing:
    team_id: str
    place: int
    total: int


def standings(team_ids: Sequence[str], totals: Mapping[str, int]) -> list[Standing]:
    order = {team_id: index for index, team_id in enumerate(team_ids)}
    ordered = sorted(team_ids, key=lambda team_id: (-totals.get(team_id, 0), order[team_id]))
    return [
        Standing(team_id=team_id, place=index + 1, total=totals.get(team_id, 0))
        for index, team_id in enumerate(ordered)
    ]
