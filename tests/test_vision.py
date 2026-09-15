from pathlib import Path

import pytest

from edith.model import VisionError, local_image_parts


def test_local_png_becomes_data_url(tmp_path: Path) -> None:
    image = tmp_path / "screen.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\nlocal-image")
    parts = local_image_parts(tmp_path, ["screen.png"])
    assert parts[0]["type"] == "image_url"
    assert parts[0]["image_url"]["url"].startswith("data:image/png;base64,")


def test_disguised_or_external_images_are_blocked(tmp_path: Path) -> None:
    fake = tmp_path / "fake.png"
    fake.write_text("not an image", encoding="utf-8")
    with pytest.raises(VisionError, match="signature"):
        local_image_parts(tmp_path, ["fake.png"])
    with pytest.raises(VisionError, match="relative"):
        local_image_parts(tmp_path, [str(fake.resolve())])
