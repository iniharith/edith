"""Explicitly targeted Windows GUI tools; never interprets shell commands."""

from __future__ import annotations

import ctypes
import importlib
import json
import os
import secrets
import subprocess
from collections.abc import Callable
from contextlib import suppress
from ctypes import wintypes
from pathlib import Path
from typing import Any

import psutil

from edith.tools.workspace import ToolError


class _KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG), ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [("ki", _KeyboardInput), ("mi", _MouseInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("value", _InputUnion)]


class WindowsBackend:
    """Win32 adapter kept separate so targeting checks can be tested without input."""

    def __init__(self) -> None:
        if os.name != "nt":
            raise ToolError("Desktop controls are available only on Windows")
        self.user32: Any = ctypes.WinDLL("user32", use_last_error=True)
        self.user32.GetForegroundWindow.restype = wintypes.HWND
        self.user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND, ctypes.POINTER(wintypes.DWORD)
        ]
        self.user32.IsWindow.argtypes = [wintypes.HWND]
        self.user32.IsWindowVisible.argtypes = [wintypes.HWND]
        self.user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        self.user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        self.user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        self.user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        self.user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        self.user32.WindowFromPoint.argtypes = [wintypes.POINT]
        self.user32.WindowFromPoint.restype = wintypes.HWND
        self.user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        self.user32.GetAncestor.restype = wintypes.HWND
        self.user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int]
        self.user32.SendInput.restype = wintypes.UINT

    def _record(self, handle: int) -> dict[str, Any]:
        pid = wintypes.DWORD()
        self.user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        process = psutil.Process(pid.value)
        length = self.user32.GetWindowTextLengthW(handle)
        title = ctypes.create_unicode_buffer(min(length, 1_000) + 1)
        self.user32.GetWindowTextW(handle, title, len(title))
        return {
            "handle": handle, "pid": pid.value, "created": process.create_time(),
            "application": process.name().lower(), "title": title.value,
        }

    def windows(self) -> list[dict[str, Any]]:
        records = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def collect(handle: int, _: int) -> bool:
            if self.user32.IsWindowVisible(handle) and self.user32.GetWindowTextLengthW(handle):
                with suppress(OSError, psutil.Error):
                    records.append(self._record(handle))
            return len(records) < 100

        callback = callback_type(collect)
        self.user32.EnumWindows(callback, 0)
        return records

    def matches(self, record: dict[str, Any]) -> bool:
        handle = record["handle"]
        if not self.user32.IsWindow(handle) or not self.user32.IsWindowVisible(handle):
            return False
        try:
            current = self._record(handle)
        except (OSError, psutil.Error):
            return False
        return all(current[key] == record[key] for key in ("pid", "created", "application"))

    def foreground(self, record: dict[str, Any]) -> bool:
        return bool(self.user32.GetForegroundWindow() == record["handle"])

    def focus(self, record: dict[str, Any]) -> None:
        self.user32.SetForegroundWindow(record["handle"])

    def modifiers_pressed(self) -> bool:
        return any(self.user32.GetAsyncKeyState(key) & 0x8000 for key in (16, 17, 18, 91, 92))

    def owns_point(self, record: dict[str, Any], x: int, y: int) -> bool:
        handle = self.user32.WindowFromPoint(wintypes.POINT(x, y))
        return bool(handle and self.user32.GetAncestor(handle, 2) == record["handle"])

    def bounds(self, record: dict[str, Any]) -> tuple[int, int, int, int]:
        rect, origin = wintypes.RECT(), wintypes.POINT(0, 0)
        if not self.user32.GetClientRect(record["handle"], ctypes.byref(rect)):
            raise ToolError("Could not inspect the target window")
        if not self.user32.ClientToScreen(record["handle"], ctypes.byref(origin)):
            raise ToolError("Could not locate the target window")
        return origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom

    def _send(self, event: _Input) -> None:
        if self.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_Input)) != 1:
            raise ToolError("Windows refused input; elevated applications are not supported")

    def click(self, x: int, y: int, guard: Callable[[], None]) -> None:
        guard()
        if not self.user32.SetCursorPos(x, y):
            raise ToolError("Could not position the pointer")
        guard()
        self._send(_Input(0, _InputUnion(mi=_MouseInput(0, 0, 0, 2, 0, 0))))
        # Always release a button we pressed, including after cancellation.
        self._send(_Input(0, _InputUnion(mi=_MouseInput(0, 0, 0, 4, 0, 0))))

    def type_text(self, text: str, guard: Callable[[], None]) -> None:
        encoded = text.encode("utf-16-le")
        for index in range(0, len(encoded), 2):
            guard()
            value = int.from_bytes(encoded[index:index + 2], "little")
            self._send(_Input(1, _InputUnion(ki=_KeyboardInput(0, value, 4, 0, 0))))
            self._send(_Input(1, _InputUnion(ki=_KeyboardInput(0, value, 6, 0, 0))))

    def key(self, key: int, guard: Callable[[], None]) -> None:
        guard()
        self._send(_Input(1, _InputUnion(ki=_KeyboardInput(key, 0, 0, 0, 0))))
        self._send(_Input(1, _InputUnion(ki=_KeyboardInput(key, 0, 2, 0, 0))))

    @staticmethod
    def launch(app: str) -> int:
        names = {"notepad": "notepad.exe", "calculator": "calc.exe", "paint": "mspaint.exe"}
        system = ctypes.create_unicode_buffer(32_768)
        kernel32: Any = ctypes.WinDLL("kernel32", use_last_error=True)
        if not kernel32.GetSystemDirectoryW(system, len(system)):
            raise ToolError("Could not find the Windows system directory")
        target = Path(system.value) / names[app]
        # No shell, no user-provided path/arguments, no inherited working-directory lookup.
        return subprocess.Popen([str(target)], cwd=system.value, shell=False).pid

    @staticmethod
    def screenshot(bounds: tuple[int, int, int, int], path: Path) -> None:
        grab = importlib.import_module("PIL.ImageGrab")
        image = grab.grab(bbox=bounds, all_screens=True)
        image.save(path, format="PNG")


class DesktopTools:
    INPUT_APPS = {"notepad.exe", "calculatorapp.exe", "calculator.exe", "mspaint.exe"}
    KEYS = {
        "enter": 0x0D, "tab": 0x09, "escape": 0x1B, "backspace": 0x08,
        "delete": 0x2E, "left": 0x25, "up": 0x26, "right": 0x27,
        "down": 0x28, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    }

    def __init__(self, workspace: Path, stop_requested: Callable[[], bool]) -> None:
        self.workspace = workspace.resolve(strict=True)
        self.stop_requested = stop_requested
        self.backend: Any = None
        self.targets: dict[str, dict[str, Any]] = {}

    def _check(self) -> None:
        if self.stop_requested():
            raise ToolError("EDITH automation was stopped")

    def _backend(self) -> Any:
        self._check()
        if self.backend is None:
            self.backend = WindowsBackend()
        return self.backend

    def desktop_windows(self) -> str:
        backend = self._backend()
        self.targets.clear()
        result = []
        for record in backend.windows():
            window_id = secrets.token_hex(8)
            self.targets[window_id] = record
            result.append({
                "window_id": window_id, "application": record["application"],
                "title": record["title"], "foreground": backend.foreground(record),
                "input_supported": record["application"] in self.INPUT_APPS,
            })
        return json.dumps({"windows": result}, ensure_ascii=False)

    def _target(self, window_id: str, *, input_required: bool = False) -> dict[str, Any]:
        backend = self._backend()
        record = self.targets.get(window_id)
        if record is None or not backend.matches(record):
            raise ToolError("Unknown or changed window; call desktop_windows again")
        if input_required and record["application"] not in self.INPUT_APPS:
            raise ToolError("Input currently supports Notepad, Calculator, and Paint only")
        self._check()
        return record

    def _guard(self, record: dict[str, Any]) -> None:
        self._check()
        if not self._backend().matches(record) or not self._backend().foreground(record):
            raise ToolError("Target lost focus; input was stopped to protect the other window")
        if self._backend().modifiers_pressed():
            raise ToolError("Release modifier keys before EDITH sends input")

    def _focus(self, record: dict[str, Any]) -> None:
        self._backend().focus(record)
        self._guard(record)

    def desktop_launch(self, app: str) -> str:
        if app not in {"notepad", "calculator", "paint"}:
            raise ToolError("Supported apps are notepad, calculator, and paint")
        pid = self._backend().launch(app)
        return json.dumps({"launched": app, "pid": pid, "next": "Call desktop_windows."})

    def desktop_click(self, window_id: str, x: int, y: int) -> str:
        record = self._target(window_id, input_required=True)
        self._focus(record)
        left, top, right, bottom = self._backend().bounds(record)
        if (
            type(x) is not int or type(y) is not int
            or not (0 <= x < right-left and 0 <= y < bottom-top)
        ):
            raise ToolError("Coordinates must be integer pixels inside the target client area")
        def guard_point() -> None:
            self._guard(record)
            if (
                self._backend().bounds(record) != (left, top, right, bottom)
                or not self._backend().owns_point(record, left + x, top + y)
            ):
                raise ToolError("Target moved or is covered; inspect the window again")

        self._backend().click(left + x, top + y, guard_point)
        return "Clicked the specified position in the selected window."

    def desktop_type(self, window_id: str, text: str) -> str:
        if not isinstance(text, str) or not text or len(text) > 2_000:
            raise ToolError("Text must contain between 1 and 2,000 characters")
        if any(ord(char) < 32 for char in text):
            raise ToolError("Use desktop_key for control keys; text cannot have control characters")
        record = self._target(window_id, input_required=True)
        self._focus(record)
        self._backend().type_text(text, lambda: self._guard(record))
        return f"Typed {len(text)} characters in the selected window."

    def desktop_key(self, window_id: str, key: str) -> str:
        if key not in self.KEYS:
            raise ToolError("Unsupported key; use one named navigation/editing key")
        record = self._target(window_id, input_required=True)
        self._focus(record)
        self._backend().key(self.KEYS[key], lambda: self._guard(record))
        return f"Pressed {key} in the selected window."

    def desktop_screenshot(self, window_id: str) -> str:
        record = self._target(window_id)
        self._focus(record)
        bounds = self._backend().bounds(record)
        if not (0 < bounds[2]-bounds[0] <= 8_192 and 0 < bounds[3]-bounds[1] <= 8_192):
            raise ToolError("The target window has no supported visible client area")
        directory = self.workspace / ".edith" / "screenshots"
        # Resolve every existing parent before creating anything through a possible symlink.
        if not directory.resolve().is_relative_to(self.workspace):
            raise ToolError("Screenshot directory escapes the approved workspace")
        directory.mkdir(parents=True, exist_ok=True)
        if not directory.resolve(strict=True).is_relative_to(self.workspace):
            raise ToolError("Screenshot directory escapes the approved workspace")
        path = directory / f"{secrets.token_hex(12)}.png"
        self._guard(record)
        self._backend().screenshot(bounds, path)
        return json.dumps({
            "path": path.relative_to(self.workspace).as_posix(),
            "width": bounds[2]-bounds[0], "height": bounds[3]-bounds[1],
            "note": "Local client-area capture; overlays from other windows may be visible.",
        })
