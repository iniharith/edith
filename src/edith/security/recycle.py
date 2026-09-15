from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from pathlib import Path

_FO_DELETE = 0x0003
_FOF_SILENT = 0x0004
_FOF_NOCONFIRMATION = 0x0010
_FOF_ALLOWUNDO = 0x0040
_FOF_NOERRORUI = 0x0400


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", ctypes.c_uint),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def recycle_to_bin(path: Path) -> None:
    """Move one existing file or directory to the Windows Recycle Bin.

    Uses the legacy SHFileOperation API so no third-party package is required.
    Raises OSError when the shell cannot recycle the item (for example oversized
    items or restrictions on this volume).
    """
    if not path.exists():
        raise FileNotFoundError(str(path))
    if not hasattr(ctypes, "windll"):
        raise OSError("Recycling is only supported on Windows")
    source_windows = str(path)
    operation = _SHFILEOPSTRUCTW()
    operation.hwnd = None
    operation.wFunc = _FO_DELETE
    operation.pFrom = source_windows + "\0"
    operation.pTo = None
    operation.fFlags = _FOF_ALLOWUNDO | _FOF_NOCONFIRMATION | _FOF_SILENT | _FOF_NOERRORUI
    operation.fAnyOperationsAborted = False
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    if result != 0:
        raise OSError(f"Recycle Bin operation failed with code {result}")
    for _ in range(50):
        if not path.exists():
            return
        time.sleep(0.1)
    raise OSError("Item was not moved to the Recycle Bin")
