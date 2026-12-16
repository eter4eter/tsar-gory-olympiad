from __future__ import annotations

import itertools

from app.domain.media import audio_kind, audio_sources, media_kind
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
        saved = rubric.get("matrix") or {}
        rubric["matrix"] = {
            f"{hits},{misses}": (
                _int(form[f"matrix-{hits}-{misses}"])
                if f"matrix-{hits}-{misses}" in form
                else _int(saved[f"{hits},{misses}"])
                if f"{hits},{misses}" in saved
                else _matrix_default(hits, misses)
            )
            for hits in range(4)
            for misses in range(4)
        }
    elif kind == "quiz_board":
        saved = list(rubric.get("places") or [])
        defaults = list(DEFAULT_PLACE_POINTS) + [0] * (8 - len(DEFAULT_PLACE_POINTS))
        rubric["places"] = [
            _int(form[f"place-{index}"])
            if f"place-{index}" in form
            else _int(saved[index])
            if index < len(saved)
            else defaults[index]
            for index in range(8)
        ]
    elif kind in MANUAL_RUBRICS and "allowed" in form:
        raw = str(form.get("allowed") or "").strip()
        rubric["allowed"] = [_int(part) for part in raw.split(",") if part.strip()] if raw else []
    return rubric


def parse_audio_lines(value) -> list[str]:
    lines = _lines(value)
    if any(audio_kind(path) is None for path in lines):
        raise ValueError("аудио — файл mp3, wav, ogg, m4a или aac")
    return lines


def _save_audio_field(form, payload: dict, field: str) -> None:
    if field not in form:
        return
    audios = parse_audio_lines(form.get(field))
    if audios:
        payload[field] = audios
    else:
        payload.pop(field, None)


def parse_payload(form, existing: dict) -> dict:
    payload = dict(existing or {})
    for field in (
        "audio",
        "outro_audio",
        "results_audio",
        "quiz_correct_audio",
        "quiz_partial_audio",
    ):
        _save_audio_field(form, payload, field)
    wrong_fields = [name for name in form if name.startswith("quiz_wrong_audio_")]
    if wrong_fields:
        raw_wrong = payload.get("quiz_wrong_audio")
        wrong = dict(raw_wrong) if isinstance(raw_wrong, dict) else {}
        for name in wrong_fields:
            team_id = name.removeprefix("quiz_wrong_audio_")
            audios = parse_audio_lines(form.get(name))
            if audios:
                wrong[team_id] = audios
            else:
                wrong.pop(team_id, None)
        if wrong:
            payload["quiz_wrong_audio"] = wrong
        else:
            payload.pop("quiz_wrong_audio", None)
    if "slides_images" in form:
        images = _lines(form.get("slides_images"))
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


def _lines(value) -> list[str]:
    return [line.strip() for line in str(value or "").splitlines() if line.strip()]


def _question_media(value) -> list[str]:
    paths = _lines(value)
    if any(media_kind(path) is None for path in paths):
        raise ValueError("в вопрос можно вложить только фото или видео")
    return paths


def build_task(
    kind: str,
    form,
    existing_payload: dict | None = None,
    existing_answer: dict | None = None,
) -> tuple[dict, dict]:
    payload = dict(existing_payload or {})
    answer = dict(existing_answer or {})
    if kind == "multi_choice3":
        rows = itertools.zip_longest(
            form.getlist("statement_id"),
            form.getlist("statement_text"),
            fillvalue="",
        )
        statements = []
        row_ids = {}
        used = set()
        counter = 0
        for row_index, (line_id, text) in enumerate(rows):
            text = str(text or "").strip()
            if not text:
                continue
            line_id = str(line_id or "").strip()
            if line_id:
                used.add(line_id)
            else:
                while True:
                    counter += 1
                    candidate = f"s{counter}"
                    if candidate not in used:
                        line_id = candidate
                        used.add(line_id)
                        break
            row_ids[row_index] = line_id
            statements.append({"id": line_id, "text": text})
        if not statements:
            raise ValueError("нужно хотя бы одно утверждение")
        correct = [
            row_ids[index]
            for index in (_int(value) for value in form.getlist("correct"))
            if index in row_ids
        ]
        if not correct:
            raise ValueError("отметьте хотя бы одно верное утверждение")
        payload["statements"] = statements
        answer["correct"] = correct
        if "explanation" in form:
            explanation = str(form.get("explanation") or "").strip()
            if explanation:
                answer["explanation"] = explanation
            else:
                answer.pop("explanation", None)
        for key in ("note", "portrait"):
            value = str(form.get(key) or "").strip()
            if value:
                payload[key] = value
            else:
                payload.pop(key, None)
    elif kind == "free_text":
        prompt = str(form.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("нужен текст задания")
        reference = str(form.get("reference") or "").strip()
        if not reference:
            raise ValueError("нужен эталон")
        payload["prompt"] = prompt
        payload["images"] = _lines(form.get("images"))
        hints = _lines(form.get("hints"))[:3]
        if hints:
            payload["hints"] = hints
        else:
            payload.pop("hints", None)
        answer["reference"] = reference
        if "explanation" in form:
            explanation = str(form.get("explanation") or "").strip()
            if explanation:
                answer["explanation"] = explanation
            else:
                answer.pop("explanation", None)
    elif kind == "single_choice":
        rows = itertools.zip_longest(
            form.getlist("item_id"),
            form.getlist("item_text"),
            fillvalue="",
        )
        items = []
        row_ids = {}
        used = set()
        counter = 0
        for row_index, (item_id, text) in enumerate(rows):
            text = str(text or "").strip()
            if not text:
                continue
            item_id = str(item_id or "").strip()
            if item_id:
                used.add(item_id)
            else:
                while True:
                    counter += 1
                    candidate = f"i{counter}"
                    if candidate not in used:
                        item_id = candidate
                        used.add(item_id)
                        break
            row_ids[row_index] = item_id
            items.append({"id": item_id, "text": text})
        if not items:
            raise ValueError("нужен хотя бы один вариант")
        raw_index = str(form.get("correct_index") or "").strip()
        if not raw_index:
            raise ValueError("выберите верный вариант")
        correct_index = _int(raw_index)
        if correct_index not in row_ids:
            raise ValueError("выберите верный вариант")
        if "prompt" in form:
            prompt = str(form.get("prompt") or "").strip()
            if prompt:
                payload["prompt"] = prompt
            else:
                payload.pop("prompt", None)
        payload["items"] = items
        payload.pop("options", None)
        answer["correct"] = row_ids[correct_index]
        if "explanation" in form:
            explanation = str(form.get("explanation") or "").strip()
            if explanation:
                answer["explanation"] = explanation
            else:
                answer.pop("explanation", None)
    elif kind == "quiz_board":
        category = str(form.get("category") or "").strip()
        question = str(form.get("question") or "").strip()
        answer_text = str(form.get("answer_text") or "").strip()
        if not category or not question or not answer_text:
            raise ValueError("заполните категорию, вопрос и ответ")
        value = _int(str(form.get("value") or "0").strip())
        if value <= 0:
            raise ValueError("номинал — целое больше нуля")
        payload["category"] = category
        payload["value"] = value
        payload["question"] = question
        payload["answer_text"] = answer_text
        if "media" in form:
            payload["media"] = _question_media(form.get("media"))
    elif kind == "video_question":
        video = str(form.get("video") or "").strip()
        if not video:
            raise ValueError("нужен путь к видео")
        payload["video"] = video
        payload["question"] = str(form.get("question") or "").strip()
        answer["reference"] = str(form.get("reference") or "").strip()
    if "description" in form:
        description = str(form.get("description") or "").strip()
        if description:
            payload["description"] = description
        else:
            payload.pop("description", None)
    return payload, answer


def task_items(payload: dict) -> list[dict]:
    return payload.get("items") or payload.get("options") or []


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
    raw_wrong = payload.get("quiz_wrong_audio")
    wrong = (
        {
            team_id: "\n".join(audio_sources(paths))
            for team_id, paths in raw_wrong.items()
        }
        if isinstance(raw_wrong, dict)
        else {}
    )
    return {
        "contest": contest,
        "matrix": matrix,
        "places": places,
        "allowed": rubric.get("allowed", MANUAL_RUBRICS.get(contest.kind, [])),
        "slides": slides,
        "images_text": "\n".join(slides.get("images") or []),
        "voice": payload.get("voice") or [],
        "audio": "\n".join(audio_sources(payload.get("audio"))),
        "outro_audio": "\n".join(audio_sources(payload.get("outro_audio"))),
        "results_audio": "\n".join(audio_sources(payload.get("results_audio"))),
        "quiz_correct_audio": "\n".join(audio_sources(payload.get("quiz_correct_audio"))),
        "quiz_partial_audio": "\n".join(audio_sources(payload.get("quiz_partial_audio"))),
        "quiz_wrong_audio": wrong,
    }
