"""Read a bounded upload and immediately dispose of its multipart spool file.

Document bytes are parsed in memory. No source filename or extracted source text
is written to the repository, media storage or a provider Files API.
"""

from fastapi import HTTPException, UploadFile


async def read_transient_upload(file: UploadFile, limit: int, label: str = "Attachment") -> bytes:
    try:
        raw = await file.read(limit + 1)
    finally:
        # Also removes a SpooledTemporaryFile that rolled over to OS temp storage.
        await file.close()
    if len(raw) > limit:
        raise HTTPException(413, f"{label} exceeds {limit // (1024 * 1024)} MB")
    return raw
