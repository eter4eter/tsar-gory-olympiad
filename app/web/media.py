import secrets
from pathlib import Path

from fastapi import HTTPException, UploadFile

MAX_BYTES = 200 * 1024 * 1024
ALLOWED_TYPES = ("image/", "video/", "audio/")
ALLOWED_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".mp4",
    ".webm",
    ".mov",
    ".m4v",
    ".mp3",
    ".wav",
    ".ogg",
    ".m4a",
    ".aac",
}


def save_upload(upload: UploadFile, media_dir: Path) -> dict:
    content_type = upload.content_type or ""
    if not content_type.startswith(ALLOWED_TYPES):
        raise HTTPException(status_code=400, detail="разрешены изображения, видео и аудио")
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=400, detail="недопустимое расширение файла")
    data = upload.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="файл больше 200 МБ")
    media_dir.mkdir(parents=True, exist_ok=True)
    name = secrets.token_hex(8) + suffix
    (media_dir / name).write_bytes(data)
    return {"path": f"/media/{name}"}
