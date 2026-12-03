from collections.abc import Mapping, Sequence

DEFAULT_PLACE_POINTS: list[int] = [8, 7, 6, 5, 4, 3, 2, 1]


def quiz_points(
    raw: Mapping[str, int],
    table: Sequence[int] = DEFAULT_PLACE_POINTS,
) -> dict[str, int]:
    result: dict[str, int] = {team_id: 0 for team_id, points in raw.items() if points < 0}
    ordered = sorted((team_id, points) for team_id, points in raw.items() if points >= 0)
    ordered.sort(key=lambda item: item[1], reverse=True)
    place = 1
    index = 0
    while index < len(ordered):
        points = ordered[index][1]
        group = [team_id for team_id, value in ordered if value == points]
        award = table[place - 1] if place - 1 < len(table) else table[-1]
        for team_id in group:
            result[team_id] = award
        index += len(group)
        place += len(group)
    return result
