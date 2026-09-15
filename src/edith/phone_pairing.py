"""Explicit QR pairing with an optional TLS listener sharing the same app/model."""

from __future__ import annotations

import asyncio
import base64
import io
import ipaddress
import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import psutil
import uvicorn

from edith.pairing import issue_pairing


def lan_addresses() -> list[str]:
    return sorted(
        {
            entry.address
            for entries in psutil.net_if_addrs().values()
            for entry in entries
            if entry.family == socket.AF_INET
            and ipaddress.ip_address(entry.address).is_private
            and not ipaddress.ip_address(entry.address).is_loopback
            and not ipaddress.ip_address(entry.address).is_link_local
        }
    )


class PhonePairing:
    def __init__(self, data: Path) -> None:
        self.data = data
        self.origin: str | None = None
        self.server: uvicorn.Server | None = None
        self.task: asyncio.Task[None] | None = None
        self.fingerprint = ""
        self.lock = asyncio.Lock()

    async def close(self) -> None:
        if self.server:
            self.server.should_exit = True
        if self.task:
            await self.task

    async def qr(self, app: Any, transport: str, host: str | None) -> dict[str, Any]:
        import qrcode  # type: ignore[import-untyped]
        import qrcode.image.svg  # type: ignore[import-untyped]
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID

        async with self.lock:
            if transport == "wifi":
                if host not in lan_addresses():
                    raise ValueError("Choose a current laptop LAN address")
                origin = f"https://{host}:8766"
                if self.origin and self.origin != origin:
                    raise ValueError("Restart EDITH before changing the Wi-Fi interface")
                if self.server is None:
                    folder = self.data / "phone-tls"
                    folder.mkdir(parents=True, exist_ok=True)
                    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
                    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "EDITH")])
                    now = datetime.now(UTC)
                    cert = (
                        x509.CertificateBuilder()
                        .subject_name(name)
                        .issuer_name(name)
                        .public_key(key.public_key())
                        .serial_number(x509.random_serial_number())
                        .not_valid_before(now - timedelta(minutes=1))
                        .not_valid_after(now + timedelta(days=30))
                        .add_extension(
                            x509.SubjectAlternativeName(
                                [x509.IPAddress(ipaddress.ip_address(str(host)))]
                            ),
                            critical=False,
                        )
                        .sign(key, hashes.SHA256())
                    )
                    key_path, cert_path = folder / "key.pem", folder / "cert.pem"
                    key_path.write_bytes(
                        key.private_bytes(
                            serialization.Encoding.PEM,
                            serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption(),
                        )
                    )
                    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
                    self.fingerprint = cert.fingerprint(hashes.SHA256()).hex()
                    self.server = uvicorn.Server(
                        uvicorn.Config(
                            app,
                            host=host,
                            port=8766,
                            ssl_keyfile=str(key_path),
                            ssl_certfile=str(cert_path),
                            lifespan="off",
                            access_log=False,
                        )
                    )
                    # Same event loop, app, and shared model as the loopback listener.
                    self.task = asyncio.create_task(self.server.serve())
                    for _ in range(100):
                        if self.server.started:
                            break
                        if self.task.done():
                            await self.task
                        await asyncio.sleep(0.05)
                    if not self.server.started:
                        raise ValueError("Wi-Fi listener could not start")
                    self.origin = origin
                endpoint = self.origin
            elif transport == "usb":
                endpoint = "http://127.0.0.1:8765"
            else:
                raise ValueError("Choose USB or Wi-Fi")
            uri = "edith://pair?" + urlencode(
                {
                    "endpoint": endpoint,
                    "code": issue_pairing(self.data),
                    "fingerprint": self.fingerprint if transport == "wifi" else "",
                }
            )
            qr = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage)
            output = io.BytesIO()
            qr.save(output)
            return {
                "image": "data:image/svg+xml;base64,"
                + base64.b64encode(output.getvalue()).decode(),
                "expires_seconds": 300,
                "transport": transport,
            }
