from __future__ import annotations

from pathlib import Path

from .validators import is_supported_file_name


def get_file_bytes(uploaded_file) -> bytes:
    if hasattr(uploaded_file, "getvalue"):
        return uploaded_file.getvalue()
    if hasattr(uploaded_file, "read"):
        return uploaded_file.read()
    raise TypeError("Unsupported file object")


def get_file_size_label(file_bytes: bytes) -> str:
    size = len(file_bytes)
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def is_supported_upload(file_name: str) -> bool:
    return is_supported_file_name(file_name)
