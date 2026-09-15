from pathlib import Path

import pytest

from edith.model.client import ModelError
from edith.model.lease import ModelLease


def test_model_lease_excludes_second_owner_and_releases(tmp_path: Path) -> None:
    first, second = ModelLease(tmp_path), ModelLease(tmp_path)
    try:
        first.acquire()
        first.acquire()
        with pytest.raises(ModelError, match="already in use"):
            second.acquire()
        first.close()
        second.acquire()
    finally:
        first.close()
        second.close()


def test_different_models_have_separate_leases(tmp_path: Path) -> None:
    first, second = ModelLease(tmp_path / "one"), ModelLease(tmp_path / "two")
    try:
        first.acquire()
        second.acquire()
    finally:
        first.close()
        second.close()
