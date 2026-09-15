from __future__ import annotations

import os
from pathlib import Path

_SYSTEM_FILES = {
    "bootmgr",
    "bootsect.bak",
    "hiberfil.sys",
    "ntdetect.com",
    "ntldr",
    "pagefile.sys",
    "swapfile.sys",
}


def norm_path(path: Path | str) -> str:
    """Case-folded, separator-normalized path string for comparison."""
    return str(Path(path)).casefold().replace("/", "\\")


def protected_roots() -> list[Path]:
    """Windows locations that EDITH refuses to mutate under any circumstances."""
    system = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")).resolve()
    drive = Path(system.anchor)
    roots = {
        system,
        drive / "Program Files",
        drive / "Program Files (x86)",
        drive / "ProgramData",
        drive / "System Volume Information",
        drive / "Recovery",
        drive / "$Recycle.Bin",
        drive / "Windows.old",
    }
    for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "ProgramData"):
        value = os.environ.get(variable)
        if value:
            roots.add(Path(value).resolve())
    return [root for root in roots if root != drive]


def is_protected_target(path: Path | str) -> bool:
    """True when EDITH must never modify the path (system guard, after symlinks)."""
    try:
        resolved = Path(path).resolve(strict=False)
    except (OSError, RuntimeError):
        return False
    norm = norm_path(resolved)
    if resolved.parent == resolved:
        return True
    if resolved.name.casefold() in _SYSTEM_FILES and norm_path(resolved.parent) == norm_path(
        resolved.anchor
    ):
        return True
    return any(
        norm == norm_path(root) or norm.startswith(norm_path(root) + "\\")
        for root in protected_roots()
    )


def is_within_roots(path: Path | str, roots: list[Path]) -> bool:
    """True when a resolved path is inside one of the supplied confirmed roots."""
    try:
        resolved = Path(path).resolve(strict=False)
    except (OSError, RuntimeError):
        return False
    norm = norm_path(resolved)
    return any(norm == norm_path(root) or norm.startswith(norm_path(root) + "\\") for root in roots)
