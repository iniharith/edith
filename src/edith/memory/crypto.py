from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes


class EncryptionError(RuntimeError):
    pass


class _DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


class WindowsDataProtector:
    """Encrypts data for the current Windows user through DPAPI."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise EncryptionError("Personal memory encryption requires Windows DPAPI")
        self._crypt32 = ctypes.windll.crypt32
        self._kernel32 = ctypes.windll.kernel32

    @staticmethod
    def _blob(value: bytes) -> tuple[_DataBlob, object]:
        buffer = ctypes.create_string_buffer(value)
        blob = _DataBlob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
        return blob, buffer

    def protect(self, value: bytes, purpose: str) -> bytes:
        source, source_buffer = self._blob(value)
        entropy, entropy_buffer = self._blob(purpose.encode("utf-8"))
        output = _DataBlob()
        if not self._crypt32.CryptProtectData(
            ctypes.byref(source),
            "EDITH local protected data",
            ctypes.byref(entropy),
            None,
            None,
            0x1,
            ctypes.byref(output),
        ):
            raise EncryptionError(f"DPAPI encryption failed with error {ctypes.get_last_error()}")
        del source_buffer, entropy_buffer
        try:
            return ctypes.string_at(output.data, output.size)
        finally:
            self._kernel32.LocalFree(output.data)

    def unprotect(self, value: bytes, purpose: str) -> bytes:
        source, source_buffer = self._blob(value)
        entropy, entropy_buffer = self._blob(purpose.encode("utf-8"))
        output = _DataBlob()
        if not self._crypt32.CryptUnprotectData(
            ctypes.byref(source),
            None,
            ctypes.byref(entropy),
            None,
            None,
            0x1,
            ctypes.byref(output),
        ):
            raise EncryptionError(f"DPAPI decryption failed with error {ctypes.get_last_error()}")
        del source_buffer, entropy_buffer
        try:
            return ctypes.string_at(output.data, output.size)
        finally:
            self._kernel32.LocalFree(output.data)
