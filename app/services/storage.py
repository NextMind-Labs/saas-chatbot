"""Tenant-scoped file storage on local disk."""
import shutil
import uuid
from pathlib import Path

from app.core.config import settings


def _base() -> Path:
    base = Path(settings.STORAGE_PATH).resolve()
    base.mkdir(parents=True, exist_ok=True)
    return base


def save_document_bytes(tenant_id: int, extension: str, data: bytes) -> str:
    """Save under tenants/<tenant_id>/documents/<uuid>.<ext>. Returns the relative path.
    The client-supplied filename is never used on disk (no path traversal)."""
    relative = Path("tenants") / str(tenant_id) / "documents" / f"{uuid.uuid4().hex}.{extension}"
    full = resolve_path(relative.as_posix())
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes(data)
    return relative.as_posix()


def resolve_path(relative_path: str) -> Path:
    base = _base()
    full = (base / relative_path).resolve()
    if not full.is_relative_to(base):
        raise ValueError("Invalid storage path")
    return full


def delete_tenant_files(tenant_id: int) -> None:
    shutil.rmtree(resolve_path(f"tenants/{int(tenant_id)}"), ignore_errors=True)


def delete_file(relative_path: str) -> None:
    try:
        resolve_path(relative_path).unlink(missing_ok=True)
    except (OSError, ValueError):
        pass
