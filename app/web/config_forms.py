import itertools

from app.domain.rank import DEFAULT_PLACE_POINTS
from app.domain.scoring import DEFAULT_MATRIX, MANUAL_RUBRICS


def _int(value) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError("ожидалось целое") from None


def _matrix_default(hits: int, misses: int) -> int:
    if (hits, misses) == (0, 0):
        return -3
    return DEFAULT_MATRIX.get((hits, misses), hits - misses)


def parse_rubric(kind: str, form, existing: dict) -> dict:
    rubric = dict(existing or {})
    if kind == "multi_choice3":
        rubric["matrix"] = {
            f"{hits},{misses}": (
                _int(form[f"matrix-{hits}-{misses}"])
                if f"matrix-{hits}-{misses}" in form
                else _matrix_default(hits, misses)
            )
            for hits in range(4)
            for misses in range(4)
        }
    elif kind == "quiz_board":
        defaults = list(DEFAULT_PLACE_POINTS) + [0] * (8 - len(DEFAULT_PLACE_POINTS))
        rubric["places"] = [
            _int(form[f"place-{index}"]) if f"place-{index}" in form else defaults[index]
            for index in range(8)
        ]
    elif kind in MANUAL_RUBRICS and "allowed" in form:
        raw = str(form.get("allowed") or "").strip()
        rubric["allowed"] = [_int(part) for part in raw.split(",") if part.strip()] if raw else []
    return rubric


def parse_payload(form, existing: dict) -> dict:
    payload = dict(existing or {})
    if "slides_images" in form:
        images = [
            line.strip()
            for line in str(form.get("slides_images") or "").splitlines()
            if line.strip()
        ]
        seconds = _int(str(form.get("slides_seconds") or "0").strip())
        if seconds < 1:
            raise ValueError("интервал слайдшоу — не меньше 1 с")
        slides = dict(payload.get("slides") or {})
        slides.update({"images": images, "seconds": seconds, "loop": "slides_loop" in form})
        payload["slides"] = slides
    if "voice_text" in form:
        voice = []
        rows = itertools.zip_longest(
            form.getlist("voice_id"),
            form.getlist("voice_text"),
            form.getlist("voice_src"),
            fillvalue="",
        )
        for index, (line_id, text, src) in enumerate(rows, start=1):
            text = str(text or "").strip()
            src = str(src or "").strip()
            if not text and not src:
                continue
            voice.append(
                {"id": str(line_id or "").strip() or f"voice-{index}", "text": text, "src": src}
            )
        payload["voice"] = voice
    return payload


def contest_view(contest) -> dict:
    rubric = contest.rubric or {}
    payload = contest.payload or {}
    saved_matrix = rubric.get("matrix") or {}
    matrix = {
        f"{hits},{misses}": _int(saved_matrix[f"{hits},{misses}"])
        if f"{hits},{misses}" in saved_matrix
        else _matrix_default(hits, misses)
        for hits in range(4)
        for misses in range(4)
    }
    places = list(DEFAULT_PLACE_POINTS) + [0] * (8 - len(DEFAULT_PLACE_POINTS))
    for index, value in enumerate((rubric.get("places") or [])[:8]):
        places[index] = _int(value)
    slides = payload.get("slides") or {}
    return {
        "contest": contest,
        "matrix": matrix,
        "places": places,
        "allowed": rubric.get("allowed", MANUAL_RUBRICS.get(contest.kind, [])),
        "slides": slides,
        "images_text": "\n".join(slides.get("images") or []),
        "voice": payload.get("voice") or [],
    }
