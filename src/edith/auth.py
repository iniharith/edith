from __future__ import annotations

import os
import secrets
from pathlib import Path

from edith.memory.crypto import WindowsDataProtector


def load_or_create_token(data_dir: Path) -> str:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "api-token.dpapi"
    legacy_path = data_dir / "api-token"
    protector = WindowsDataProtector()
    if path.exists():
        token = protector.unprotect(path.read_bytes(), "edith:api-token").decode("ascii").strip()
        if len(token) >= 32:
            return token
    token = ""
    if legacy_path.exists():
        token = legacy_path.read_text(encoding="ascii").strip()
    if len(token) < 32:
        token = secrets.token_urlsafe(32)
    temporary = data_dir / f".api-token-{secrets.token_hex(8)}.tmp"
    temporary.write_bytes(protector.protect(token.encode("ascii"), "edith:api-token"))
    os.replace(temporary, path)
    legacy_path.unlink(missing_ok=True)
    return token


def main() -> None:
    from edith.config import Settings

    settings = Settings.from_env()
    print(load_or_create_token(settings.data_dir))
