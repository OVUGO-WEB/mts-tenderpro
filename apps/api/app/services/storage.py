import os
import hashlib
import uuid
from pathlib import Path
from fastapi import UploadFile
from ..config import settings
from ..core.enterprise_security import scan_file

ALLOWED_MIME = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "image/jpeg",
    "image/png",
    "image/tiff",
    "image/jpg",
}

# Magic bytes for content validation (first N bytes of each file type)
MAGIC_BYTES: dict[str, list[bytes]] = {
    ".pdf": [b"%PDF"],
    ".docx": [b"PK"],
    ".xlsx": [b"PK"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".tiff": [b"II*\x00", b"MM\x00*"],
    ".tif": [b"II*\x00", b"MM\x00*"],
}

STORAGE_DIR = Path(settings.storage_local_path)
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

def _validate_magic_bytes(data: bytes, filename: str) -> bool:
    """Check file magic bytes match declared extension."""
    ext = Path(filename or "").suffix.lower()
    expected = MAGIC_BYTES.get(ext)
    if not expected:
        return False
    return any(data.startswith(magic) for magic in expected)

def validate_file(file: UploadFile):
    if file.content_type not in ALLOWED_MIME:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in [".pdf",".docx",".xlsx",".jpg",".jpeg",".png",".tiff",".tif"]:
            raise ValueError(f"File type not allowed: {file.content_type}")

def validate_file_content(data: bytes, filename: str):
    """Validate actual file content via magic bytes — call after reading upload."""
    ext = Path(filename or "").suffix.lower()
    if ext in MAGIC_BYTES:
        if not _validate_magic_bytes(data, filename):
            raise ValueError(f"File content does not match declared type ({ext}) — possible spoofing attempt")

def validate_and_scan(data: bytes, filename: str):
    scan = scan_file(data, filename)
    if not scan["clean"]:
        raise ValueError(f"File rejected: {scan['reason']}")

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

def _get_s3_client():
    import boto3
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
    )

class StorageProvider:
    def save(self, data: bytes, filename: str, subfolder: str = "general") -> str:
        if settings.storage_provider in ("local", "mock"):
            return save_local(data, filename, subfolder)
        if settings.storage_provider == "s3":
            key = f"{subfolder}/{uuid.uuid4().hex}_{filename}"
            client = _get_s3_client()
            client.put_object(
                Bucket=settings.s3_bucket,
                Key=key,
                Body=data,
                ContentType="application/octet-stream",
            )
            return f"s3://{settings.s3_bucket}/{key}"
        return save_local(data, filename, subfolder)

    def load(self, path: str) -> bytes:
        if path.startswith("s3://"):
            from urllib.parse import urlparse
            parsed = urlparse(path)
            client = _get_s3_client()
            resp = client.get_object(Bucket=parsed.netloc, Key=parsed.path.lstrip("/"))
            return resp["Body"].read()
        return load_local(path)

storage_provider = StorageProvider()
