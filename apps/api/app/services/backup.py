"""
Backup & Recovery Service (§46)

Provides backup management via API:
  - Trigger backups (SQLite/PostgreSQL)
  - List available backups
  - Verify backup integrity
  - Manage retention
  - PITR status for PostgreSQL
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from sqlalchemy.orm import Session

from ..config import settings


# ---------------------------------------------------------------------------
# Result structures
# ---------------------------------------------------------------------------

@dataclass
class BackupInfo:
    filename: str
    path: str
    size_bytes: int
    created_at: str
    backup_type: str          # db_sqlite, db_postgresql, storage, full
    encrypted: bool
    verified: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "path": self.path,
            "size_bytes": self.size_bytes,
            "size_human": self._human_size(),
            "created_at": self.created_at,
            "backup_type": self.backup_type,
            "encrypted": self.encrypted,
            "verified": self.verified,
        }

    def _human_size(self) -> str:
        size = self.size_bytes
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"


@dataclass
class BackupResult:
    success: bool
    message: str
    backup: BackupInfo | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        result = {
            "success": self.success,
            "message": self.message,
        }
        if self.backup:
            result["backup"] = self.backup.to_dict()
        if self.error:
            result["error"] = self.error
        return result


# ---------------------------------------------------------------------------
# Backup manager
# ---------------------------------------------------------------------------

class BackupManager:
    """Manages database and storage backups."""

    def __init__(self, backup_dir: str | None = None, storage_dir: str | None = None):
        self.backup_dir = Path(backup_dir or os.environ.get("BACKUP_DIR", "./backups"))
        self.storage_dir = Path(storage_dir or os.environ.get("STORAGE_DIR", "./storage"))
        self.retention_days = int(os.environ.get("BACKUP_RETENTION_DAYS", "30"))
        self.encryption_key = os.environ.get("ENCRYPTION_KEY", "")
        self.database_url = settings.database_url

        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def _timestamp(self) -> str:
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def _db_type(self) -> str:
        if self.database_url.startswith("sqlite"):
            return "sqlite"
        if self.database_url.startswith("postgresql"):
            return "postgresql"
        return "unknown"

    def list_backups(self) -> list[BackupInfo]:
        """List all available backups."""
        backups = []

        if not self.backup_dir.exists():
            return backups

        for f in sorted(self.backup_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if f.is_file():
                stat = f.stat()
                name = f.name

                # Determine type from filename
                if "storage" in name:
                    btype = "storage"
                elif "db" in name:
                    btype = f"db_{self._db_type()}"
                else:
                    btype = "unknown"

                backups.append(BackupInfo(
                    filename=name,
                    path=str(f),
                    size_bytes=stat.st_size,
                    created_at=datetime.fromtimestamp(stat.st_mtime).isoformat(),
                    backup_type=btype,
                    encrypted=name.endswith(".enc"),
                ))

        return backups

    def create_backup(self, backup_type: str = "full") -> BackupResult:
        """Create a backup."""
        try:
            if backup_type == "db":
                return self._backup_db()
            elif backup_type == "storage":
                return self._backup_storage()
            elif backup_type == "full":
                db_result = self._backup_db()
                storage_result = self._backup_storage()
                return BackupResult(
                    success=db_result.success and storage_result.success,
                    message=f"Full backup: DB {'OK' if db_result.success else 'FAIL'}, "
                            f"Storage {'OK' if storage_result.success else 'FAIL'}",
                )
            else:
                return BackupResult(success=False, message=f"Unknown backup type: {backup_type}")
        except Exception as e:
            return BackupResult(success=False, message="Backup failed", error=str(e))

    def _backup_db(self) -> BackupResult:
        """Create database backup."""
        db_type = self._timestamp()
        filename = f"db_backup_{self._timestamp()}"

        if self._db_type() == "sqlite":
            return self._backup_sqlite(filename)
        elif self._db_type() == "postgresql":
            return self._backup_postgresql(filename)
        else:
            return BackupResult(success=False, message=f"Unsupported database type: {self.database_url}")

    def _backup_sqlite(self, filename: str) -> BackupResult:
        """SQLite backup using VACUUM INTO."""
        db_path = self.database_url.replace("sqlite:///", "")
        if not os.path.exists(db_path):
            return BackupResult(success=False, message=f"SQLite DB not found: {db_path}")

        backup_path = self.backup_dir / f"{filename}.sqlite"

        try:
            import sqlite3
            conn = sqlite3.connect(db_path)
            conn.execute(f"VACUUM INTO '{backup_path}'")
            conn.close()
        except Exception:
            # Fallback to file copy
            shutil.copy2(db_path, backup_path)

        # Compress
        compressed = self._compress(backup_path)

        # Encrypt if key provided
        final_path = self._encrypt_if_configured(compressed)

        backup_info = BackupInfo(
            filename=final_path.name,
            path=str(final_path),
            size_bytes=final_path.stat().st_size,
            created_at=datetime.now().isoformat(),
            backup_type="db_sqlite",
            encrypted=final_path.suffix == ".enc",
        )

        return BackupResult(success=True, message="SQLite backup created", backup=backup_info)

    def _backup_postgresql(self, filename: str) -> BackupResult:
        """PostgreSQL backup using pg_dump."""
        backup_path = self.backup_dir / f"{filename}.dump"

        # Parse connection info from URL
        # postgresql+psycopg2://user:pass@host:port/db
        url = self.database_url.replace("postgresql+psycopg2://", "postgresql://")

        try:
            env = os.environ.copy()
            result = subprocess.run(
                ["pg_dump", "--format=custom", f"--file={backup_path}", url],
                capture_output=True, text=True, env=env
            )

            if result.returncode != 0:
                return BackupResult(success=False, message="pg_dump failed", error=result.stderr)

        except FileNotFoundError:
            return BackupResult(success=False, message="pg_dump not found — install PostgreSQL client tools")

        compressed = self._compress(backup_path)
        final_path = self._encrypt_if_configured(compressed)

        backup_info = BackupInfo(
            filename=final_path.name,
            path=str(final_path),
            size_bytes=final_path.stat().st_size,
            created_at=datetime.now().isoformat(),
            backup_type="db_postgresql",
            encrypted=final_path.suffix == ".enc",
        )

        return BackupResult(success=True, message="PostgreSQL backup created", backup=backup_info)

    def _backup_storage(self) -> BackupResult:
        """Backup storage directory."""
        if not self.storage_dir.exists():
            return BackupResult(success=False, message=f"Storage directory not found: {self.storage_dir}")

        filename = f"storage_backup_{self._timestamp()}"
        backup_path = self.backup_dir / f"{filename}.tar"

        try:
            import tarfile
            with tarfile.open(backup_path, "w:gz") as tar:
                tar.add(self.storage_dir, arcname=self.storage_dir.name)
        except Exception as e:
            return BackupResult(success=False, message="Storage backup failed", error=str(e))

        final_path = self._encrypt_if_configured(backup_path)

        backup_info = BackupInfo(
            filename=final_path.name,
            path=str(final_path),
            size_bytes=final_path.stat().st_size,
            created_at=datetime.now().isoformat(),
            backup_type="storage",
            encrypted=final_path.suffix == ".enc",
        )

        return BackupResult(success=True, message="Storage backup created", backup=backup_info)

    def verify_backup(self, filename: str) -> BackupResult:
        """Verify backup integrity."""
        backup_path = self.backup_dir / filename

        if not backup_path.exists():
            return BackupResult(success=False, message=f"Backup not found: {filename}")

        if filename.endswith(".enc"):
            return BackupResult(success=True, message="Encrypted backup — verification requires decryption first")

        if filename.endswith(".sqlite"):
            return self._verify_sqlite(backup_path)
        elif filename.endswith(".dump") or filename.endswith(".dump.gz"):
            return self._verify_postgresql(backup_path)
        elif filename.endswith(".tar") or filename.endswith(".tar.gz"):
            return self._verify_storage(backup_path)
        else:
            return BackupResult(success=False, message="Unknown backup format")

    def _verify_sqlite(self, path: Path) -> BackupResult:
        """Verify SQLite backup."""
        try:
            db_path = path
            if path.suffix == ".gz":
                import gzip
                import tempfile
                with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
                    with gzip.open(path, "rb") as gz:
                        tmp.write(gz.read())
                    db_path = Path(tmp.name)

            import sqlite3
            conn = sqlite3.connect(str(db_path))
            result = conn.execute("PRAGMA integrity_check").fetchone()[0]
            conn.close()

            if db_path != path:
                db_path.unlink(missing_ok=True)

            if result == "ok":
                return BackupResult(success=True, message="SQLite backup integrity verified")
            return BackupResult(success=False, message=f"Integrity check failed: {result}")
        except Exception as e:
            return BackupResult(success=False, message="Verification failed", error=str(e))

    def _verify_postgresql(self, path: Path) -> BackupResult:
        """Verify PostgreSQL backup."""
        try:
            result = subprocess.run(
                ["pg_restore", "--list", str(path)],
                capture_output=True, text=True
            )
            if result.returncode == 0:
                return BackupResult(success=True, message="PostgreSQL backup verified")
            return BackupResult(success=False, message="pg_restore verification failed", error=result.stderr)
        except FileNotFoundError:
            return BackupResult(success=False, message="pg_restore not found")

    def _verify_storage(self, path: Path) -> BackupResult:
        """Verify storage backup."""
        try:
            import tarfile
            with tarfile.open(path, "r:gz") as tar:
                members = tar.getmembers()
            return BackupResult(success=True, message=f"Storage backup valid — {len(members)} files")
        except Exception as e:
            return BackupResult(success=False, message="Storage backup verification failed", error=str(e))

    def cleanup_old_backups(self) -> int:
        """Remove backups older than retention period."""
        if not self.backup_dir.exists():
            return 0

        cutoff = datetime.now() - timedelta(days=self.retention_days)
        count = 0

        for f in self.backup_dir.iterdir():
            if f.is_file():
                mtime = datetime.fromtimestamp(f.stat().st_mtime)
                if mtime < cutoff:
                    f.unlink()
                    count += 1

        return count

    def _compress(self, path: Path) -> Path:
        """Compress a file with gzip."""
        if path.suffix == ".gz":
            return path
        compressed = path.with_suffix(path.suffix + ".gz")
        import gzip
        with open(path, "rb") as f_in:
            with gzip.open(compressed, "wb", compresslevel=9) as f_out:
                shutil.copyfileobj(f_in, f_out)
        path.unlink(missing_ok=True)
        return compressed

    def _encrypt_if_configured(self, path: Path) -> Path:
        """Encrypt file if encryption key is configured."""
        if not self.encryption_key:
            return path
        # Use openssl for file encryption
        encrypted = path.with_suffix(path.suffix + ".enc")
        try:
            subprocess.run(
                ["openssl", "enc", "-aes-256-cbc", "-salt", "-pbkdf2",
                 "-in", str(path), "-out", str(encrypted),
                 "-pass", f"pass:{self.encryption_key}"],
                check=True, capture_output=True
            )
            path.unlink(missing_ok=True)
            return encrypted
        except (subprocess.CalledProcessError, FileNotFoundError):
            # If openssl not available, return unencrypted
            return path


# Singleton
backup_manager = BackupManager()
