from app.store.events import create_event
from app.store.teams import create_team, delete_team, list_teams, team_by_ip, update_team


def test_team_crud_and_ip(conn):
    ev = create_event(conn, "Олимпиада 2026", "2026-12-20")
    a = create_team(conn, ev.id, "КОСМОСТАРZ", "3 факультет", "#E4B04A", "10.0.0.11")
    b = create_team(conn, ev.id, "РОСЗДРАВКОМИТЕТ", "4 факультет")
    assert [t.name for t in list_teams(conn, ev.id)] == ["КОСМОСТАРZ", "РОСЗДРАВКОМИТЕТ"]
    assert team_by_ip(conn, ev.id, "10.0.0.11").id == a.id
    update_team(conn, b.id, name="БЛЕДНЫЕ", position=0)
    assert list_teams(conn, ev.id)[0].name == "БЛЕДНЫЕ"
    delete_team(conn, a.id)
    assert len(list_teams(conn, ev.id)) == 1
