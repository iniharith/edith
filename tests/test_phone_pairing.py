from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pytest
import qrcode

from edith.pairing import consume_pairing
from edith.phone_pairing import PhonePairing


async def test_usb_qr_has_single_use_nonce(tmp_path: Path) -> None:
    pairing = PhonePairing(tmp_path)
    with patch("qrcode.make", wraps=qrcode.make) as make:
        result = await pairing.qr(None, "usb", None)
    query = parse_qs(urlsplit(make.call_args.args[0]).query)
    assert query["endpoint"] == ["http://127.0.0.1:8765"]
    assert result["image"].startswith("data:image/svg+xml;base64,")
    assert consume_pairing(tmp_path, query["code"][0])
    assert not consume_pairing(tmp_path, query["code"][0])
    assert pairing.server is None


async def test_wifi_rejects_nonlocal_interface(tmp_path: Path) -> None:
    with (
        patch("edith.phone_pairing.lan_addresses", return_value=["192.168.1.20"]),
        pytest.raises(ValueError, match="current laptop"),
    ):
        await PhonePairing(tmp_path).qr(None, "wifi", "8.8.8.8")
