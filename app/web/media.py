import secrets
from pathlib import Path

from fastapi import HTTPException, UploadFile

MAX_BYTES = 200 * 1024 * 1024
ALLOWED_TYPES = ("image/", "video/")


def save_upload(upload: UploadFile, media_dir: Path) -> dict:
    content_type = upload.content_type or ""
    if not content_type.startswith(ALLOWED_TYPES):
        raise HTTPException(status_code=400, detail="разрешены только изображения и видео")
    suffix = Path(upload.filename or "").suffix.lower()
    if not suffix:
        raise HTTPException(status_code=400, detail="у файла нет расширения")
    data = upload.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="файл больше 200 МБ")
    media_dir.mkdir(parents=True, exist_ok=True)
    name = secrets.token_hex(8) + suffix
    (media_dir / name).write_bytes(data)
    return {"path": f"/media/{name}"}
