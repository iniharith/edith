"""Local always-on-top desktop pet served from the EDITH loopback origin."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles


def install_pet(app: FastAPI) -> None:
    root = Path(__file__).resolve().parents[2]
    assets = root / "apps/pet/ui"
    if assets.is_dir():
        app.mount("/pet", StaticFiles(directory=assets), name="pet")