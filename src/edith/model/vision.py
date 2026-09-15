from __future__ import annotations

import base64
from pathlib import Path
from typing import Any


class VisionError(ValueError):
    pass


_MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def _valid_signature(data: bytes, suffix: str) -> bool:
    if suffix == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in {".jpg", ".jpeg"}:
        return data.startswith(b"\xff\xd8\xff")
    if suffix == ".webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def local_image_parts(
    workspace: Path, image_paths: list[str], max_bytes: int = 10_000_000
) -> list[dict[str, Any]]:
    if len(image_paths) > 4:
        raise VisionError("A maximum of four images is allowed per request")
    parts: list[dict[str, Any]] = []
    for relative in image_paths:
        candidate = Path(relative)
        if candidate.is_absolute():
            raise VisionError("Image paths must be relative to the approved workspace")
        if ".." in candidate.parts:
            raise VisionError("Image path escapes the approved workspace")
        try:
            resolved = (workspace / candidate).resolve(strict=True)
        except FileNotFoundError as exc:
            raise VisionError(f"Image does not exist: {relative}") from exc
        if not resolved.is_relative_to(workspace):
            raise VisionError("Image path escapes the approved workspace")
        mime_type = _MIME_TYPES.get(resolved.suffix.lower())
        if mime_type is None:
            raise VisionError("Vision supports PNG, JPEG, and WebP images only")
        if not resolved.is_file() or resolved.stat().st_size > max_bytes:
            raise VisionError("Image must be a file no larger than 10 MB")
        data = resolved.read_bytes()
        if not _valid_signature(data, resolved.suffix.lower()):
            raise VisionError(f"Image signature does not match its extension: {relative}")
        encoded = base64.b64encode(data).decode("ascii")
        parts.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime_type};base64,{encoded}"},
            }
        )
    return parts
