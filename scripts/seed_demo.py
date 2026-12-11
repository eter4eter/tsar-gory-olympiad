"""Демо-олимпиада: 8 команд и 5 конкурсов всех видов."""

from __future__ import annotations

import argparse
from pathlib import Path

from app.db import connect, init_db
from app.store.content import create_contest, create_task
from app.store.events import create_event, list_events
from app.store.teams import create_team

EVENT_NAME = "Демо-олимпиада"
COLORS = ["#e05a5a", "#e0a95a", "#c9e05a", "#5ae07a", "#5ae0c9", "#5a9ae0", "#9a5ae0", "#e05ac0"]


def seed_demo(conn) -> str | None:
    events = list_events(conn)
    for event in events:
        if event.name == EVENT_NAME:
            return event.id
    if events:
        return None
    event = create_event(conn, EVENT_NAME, "2026-12-20")
    for index, color in enumerate(COLORS, start=1):
        create_team(conn, event.id, f"Команда {index}", f"{index} факультет", color)

    contest = create_contest(conn, event.id, 1, 1, "multi_choice3", "Исправленному верить", 120, 420)
    create_task(
        conn,
        contest.id,
        1,
        payload={
            "statements": [
                {"id": "a", "text": "Первый закон термодинамики"},
                {"id": "b", "text": "Второй закон термодинамики"},
                {"id": "c", "text": "Закон Гесса"},
            ]
        },
        answer={"correct": ["a", "b"]},
    )

    contest = create_contest(conn, event.id, 1, 2, "free_text", "Где логика?", 120, 420)
    create_task(
        conn,
        contest.id,
        1,
        payload={"images": [], "prompt": "Опишите механизм развития отёка"},
        answer={"reference": "повышение гидростатического давления"},
    )

    contest = create_contest(conn, event.id, 1, 3, "single_choice", "Один из четырёх", 60, 300)
    create_task(
        conn,
        contest.id,
        1,
        payload={
            "options": [
                {"id": "a", "text": "Гипоксия"},
                {"id": "b", "text": "Гиперкапния"},
                {"id": "c", "text": "Алкалоз"},
                {"id": "d", "text": "Ацидоз"},
            ]
        },
        answer={"correct": "a"},
    )

    contest = create_contest(conn, event.id, 2, 1, "quiz_board", "Свояк", 0, 2400)
    for number, (category, value) in enumerate(
        [("А", 10), ("А", 20), ("Б", 30), ("Б", 40), ("В", 50)], start=1
    ):
        create_task(
            conn,
            contest.id,
            number,
            payload={
                "category": category,
                "value": value,
                "question": f"Вопрос за {value}",
                "answer_text": f"Ответ за {value}",
            },
            answer={},
        )

    contest = create_contest(conn, event.id, 3, 1, "video_question", "Видео-вопрос", 0, 0)
    create_task(
        conn,
        contest.id,
        1,
        payload={"video": "/media/demo.mp4", "question": "Видео-вопрос"},
        answer={"reference": "Эталон"},
    )
    return event.id


def main() -> None:
    parser = argparse.ArgumentParser(description="Заполнить базу демо-олимпиадой")
    parser.add_argument("--db", default="data/olympiad.sqlite3")
    args = parser.parse_args()
    path = Path(args.db)
    init_db(path)
    conn = connect(path)
    event_id = seed_demo(conn)
    if event_id is None:
        print("в базе уже есть олимпиада — демо не добавляю")
    else:
        print(f"event: {event_id}")
    conn.close()


if __name__ == "__main__":
    main()
