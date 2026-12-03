import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PIN = "2468"


@dataclass(frozen=True)
class Settings:
    db_path: Path
    media_dir: Path
    pin: str
    port: int


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    return Settings(
        db_path=Path(env.get("OLYMPIAD_DB", "data/olympiad.sqlite3")),
        media_dir=Path(env.get("OLYMPIAD_MEDIA", "media")),
        pin=env.get("OLYMPIAD_PIN", DEFAULT_PIN),
        port=int(env.get("PORT", "8000")),
    )
