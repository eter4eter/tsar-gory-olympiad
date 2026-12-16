from __future__ import annotations

from pathlib import PurePosixPath

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
VIDEO_SUFFIXES = {".mp4", ".webm", ".mov", ".m4v"}
AUDIO_SUFFIXES = {".mp3", ".wav", ".ogg", ".m4a", ".aac"}
MEDIA_SUFFIXES = IMAGE_SUFFIXES | VIDEO_SUFFIXES | AUDIO_SUFFIXES


def media_kind(path: str) -> str | None:
    suffix = PurePosixPath(str(path)).suffix.lower()
    if suffix in VIDEO_SUFFIXES:
        return "video"
    if suffix in IMAGE_SUFFIXES:
        return "image"
    return None


def audio_kind(path: str) -> str | None:
    suffix = PurePosixPath(str(path)).suffix.lower()
    return "audio" if suffix in AUDIO_SUFFIXES else None


def audio_sources(value) -> list[str]:
    if isinstance(value, str):
        raw = [value]
    elif isinstance(value, (list, tuple)):
        raw = value
    else:
        raw = []
    return [str(item).strip() for item in raw if str(item or "").strip()]


def media_items(paths) -> list[dict]:
    items = []
    for path in paths or []:
        kind = media_kind(path)
        if kind is not None:
            items.append({"path": str(path), "kind": kind})
    return items
