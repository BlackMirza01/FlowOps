"""MinIO stand-in: store blobs under files/."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from flowops.config import FILES_DIR, get_settings


def save_bytes(data: bytes, *, filename: str, folder: str = "uploads") -> Path:
    get_settings()
    dest_dir = FILES_DIR / folder
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe = Path(filename).name or "blob.bin"
    path = dest_dir / f"{uuid4().hex[:8]}_{safe}"
    path.write_bytes(data)
    return path


def save_text(text: str, *, filename: str, folder: str = "uploads") -> Path:
    return save_bytes(text.encode("utf-8"), filename=filename, folder=folder)


def read_relative(rel: str) -> bytes:
    root = FILES_DIR.resolve()
    path = (root / rel).resolve()
    if not path.is_relative_to(root):
        raise ValueError("path escapes the files directory")
    return path.read_bytes()
