from __future__ import annotations

import json
import sqlite3

from app.domain.media import audio_sources

AUDIO_KEYS = (
    "start_audio",
    "pause_audio",
    "resume_audio",
    "results_audio",
    "round_results_audio",
    "final_audio",
)


def get_json(conn: sqlite3.Connection, key: str, default=None):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return default
    return json.loads(row["value"])


def set_json(conn: sqlite3.Connection, key: str, value) -> None:
    conn.execute(
        "INSERT INTO settings(key, value) VALUES(?, ?)"
        " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, json.dumps(value, ensure_ascii=False)),
    )
    conn.commit()


def get_audio_setting(conn: sqlite3.Connection, key: str) -> list[str]:
    return audio_sources(get_json(conn, key, []) or [])


def get_audio_settings(conn: sqlite3.Connection) -> dict[str, list[str]]:
    return {key: get_audio_setting(conn, key) for key in AUDIO_KEYS}


def save_audio_settings(conn: sqlite3.Connection, values: dict) -> None:
    for key in AUDIO_KEYS:
        if key in values:
            set_json(conn, key, audio_sources(values[key]))
