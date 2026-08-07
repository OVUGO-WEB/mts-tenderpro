import os
import hashlib
import uuid
from pathlib import Path
from fastapi import UploadFile
from ..config import settings

ALLOWED_MIME = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "image/jpeg",
    "image/png",
    "image/tiff",
    "image/jpg",
}

STORAGE_DIR = Path(settings.storage_local_path)
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

def validate_file(file: UploadFile):
    if file.content_type not in ALLOWED_MIME:
        # also allow generic octet with pdf extension fallback
        ext = Path(file.filename or "").suffix.lower()
        if ext not in [".pdf",".docx",".xlsx",".jpg",".jpeg",".png",".tiff",".tif"]:
            raise ValueError(f"File type not allowed: {file.content_type}")
    # size check happens after read

def compute_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def save_local(data: bytes, filename: str, subfolder: str = "general") -> str:
    folder = STORAGE_DIR / subfolder
    folder.mkdir(parents=True, exist_ok=True)
    unique = f"{uuid.uuid4().hex}_{filename}"
    path = folder / unique
    path.write_bytes(data)
    return str(path)

def load_local(path: str) -> bytes:
    return Path(path).read_bytes()

class StorageProvider:
    """Abstraction — currently local dev. S3/MinIO in prod."""
    def save(self, data: bytes, filename: str, subfolder: str = "general") -> str:
        if settings.storage_provider in ("local","mock"):
            return save_local(data, filename, subfolder)
        # S3 placeholder — in production would use boto3
        # For now fall back to local and label as DEVELOPMENT PROVIDER
        return save_local(data, filename, subfolder)

    def load(self, path: str) -> bytes:
        return load_local(path)

storage_provider = StorageProvider()
