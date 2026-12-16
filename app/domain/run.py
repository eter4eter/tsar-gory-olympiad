from dataclasses import dataclass


@dataclass
class Run:
    id: str
    event_id: str
    state: dict
    created_at: float
    updated_at: float


def fresh_state() -> dict:
    return {
        "contest_id": None,
        "phase": "idle",
        "work_deadline": None,
        "paused_remaining": None,
        "extensions": {},
        "slides_started_at": None,
        "audio": None,
        "sound": None,
        "pending_quiz": None,
        "quiz_wrong_pending": False,
        "voice": None,
        "video": None,
        "quiz": None,
    }

