"""Single-use display pairing issued by the trusted local launcher."""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from pathlib import Path


def issue_pairing(data_dir: Path) -> str:
    directory = data_dir / "display-pairing"
    directory.mkdir(parents=True, exist_ok=True)
    code = secrets.token_urlsafe(32)
    digest = hashlib.sha256(code.encode()).hexdigest()
    (directory / f"{digest}.json").write_text(
        json.dumps({"expires": time.time() + 300}), encoding="utf-8"
    )
    return code


def consume_pairing(data_dir: Path, code: str) -> bool:
    if not 32 <= len(code) <= 100:
        return False
    digest = hashlib.sha256(code.encode()).hexdigest()
    path = data_dir / "display-pairing" / f"{digest}.json"
    claimed = path.with_suffix(".claimed")
    try:
        path.rename(claimed)
    except OSError:
        return False
    try:
        return float(json.loads(claimed.read_text(encoding="utf-8"))["expires"]) > time.time()
    except (OSError, ValueError, KeyError):
        return False
    finally:
        claimed.unlink(missing_ok=True)


def main() -> None:
    from edith.config import Settings

    print(issue_pairing(Settings.from_env().data_dir))


if __name__ == "__main__":
    main()
