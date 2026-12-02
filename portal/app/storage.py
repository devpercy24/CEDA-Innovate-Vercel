"""Local filesystem or durable private database storage."""
import os
from pathlib import Path
from urllib.parse import quote
from fastapi import HTTPException
from fastapi.responses import FileResponse, Response
from .models import StoredFile

ON_VERCEL = os.getenv('VERCEL') == '1'
DATABASE_STORAGE = ON_VERCEL or os.getenv('CEDA_STORAGE') == 'database'
ROOT = Path(os.getenv('UPLOAD_DIR', str(Path(__file__).resolve().parents[1] / 'private_uploads')))
MAX_DOCUMENT_BYTES = 4_000_000 if ON_VERCEL else 5 * 1024 * 1024
MAX_DOCUMENT_LABEL = '4 MB' if ON_VERCEL else '5 MB'


def save_file(db, key, payload, *, avatar=False):
    if DATABASE_STORAGE:
        db.add(StoredFile(storage_key=key, payload=payload))
    else:
        folder = ROOT / 'avatars' if avatar else ROOT
        folder.mkdir(parents=True, exist_ok=True)
        (folder / key).write_bytes(payload)


def delete_file(db, key, *, avatar=False):
    if DATABASE_STORAGE:
        record = db.get(StoredFile, key)
        if record is not None:
            db.delete(record)
    else:
        folder = ROOT / 'avatars' if avatar else ROOT
        (folder / key).unlink(missing_ok=True)


def serve_file(db, key, *, avatar=False, filename=None):
    media_type = 'image/jpeg' if avatar else 'application/octet-stream'
    headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'}
    if DATABASE_STORAGE:
        record = db.get(StoredFile, key)
        if record is None:
            raise HTTPException(404)
        if filename is not None:
            headers['Content-Disposition'] = "attachment; filename*=UTF-8''" + quote(filename, safe='')
        return Response(content=record.payload, media_type=media_type, headers=headers)
    path = (ROOT / 'avatars' if avatar else ROOT) / key
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type=media_type, filename=filename, headers=headers)
