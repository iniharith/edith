"""Exclusive process lease for memory-heavy local model instances."""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from pathlib import Path
from typing import BinaryIO

from edith.model.client import ModelError


class ModelLease:
    def __init__(self, model_path: Path) -> None:
        identity = hashlib.sha256(str(model_path.resolve()).casefold().encode()).hexdigest()[:24]
        self.path = Path(tempfile.gettempdir()) / f"edith-model-{identity}.lock"
        self._file: BinaryIO | None = None

    def acquire(self) -> None:
        if self._file is not None:
            return
        handle = self.path.open("a+b")
        try:
            if handle.seek(0, os.SEEK_END) == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            handle.close()
            raise ModelError(
                "EDITH model is already in use by another local process. "
                "Finish training/evaluation or close its loaded server before trying again."
            ) from exc
        self._file = handle

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None

    def __del__(self) -> None:
        self.close()
