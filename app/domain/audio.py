from __future__ import annotations

import secrets

from app.domain.media import audio_sources


def audio_state(srcs, stage: str, now: float, contest_id: str | None = None) -> dict | None:
    items = audio_sources(srcs)
    if not items:
        return None
    return {
        "srcs": items,
        "stage": stage,
        "started_at": now,
        "key": secrets.token_hex(6),
        "contest_id": contest_id,
    }


def quiz_button_audio(payload: dict, button: str, team_id: str | None = None) -> list[str]:
    if button == "correct":
        return audio_sources((payload or {}).get("quiz_correct_audio"))
    if button == "partial":
        return audio_sources((payload or {}).get("quiz_partial_audio"))
    if button == "wrong":
        mapping = (payload or {}).get("quiz_wrong_audio")
        if not isinstance(mapping, dict) or not team_id:
            return []
        return audio_sources(mapping.get(team_id))
    return []
