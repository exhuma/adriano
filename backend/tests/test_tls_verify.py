"""
Tests for the TLS settings of the outbound HTTPS clients.

The settings are ``ADRIANO_TLS_VERIFY``, which is for network sources
only, and ``ADRIANO_EXTRA_CA_CERTS``, which sign-in uses as well.

Each client talks to a real local HTTPS server whose certificate is
self-signed, i.e. issued by a CA the client does not trust -- the
situation of an instance behind an internal certificate authority.
With verification on the request must fail, unless that certificate is
trusted as an extra CA; with verification off it must succeed.
"""

import json
import ssl
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.main import create_app
from app.sources.gitlab_api import open_client
from app.tls import outbound_ssl_context
from tests.auth_helpers import https_client
from tests.tls_helpers import write_self_signed


class _JsonHandler(BaseHTTPRequestHandler):
    """Answer every GET with a provider's discovery document."""

    def do_GET(self) -> None:
        """Send the JSON body, which is as good as any for GitLab."""
        issuer = f"https://{self.headers['Host']}"
        body = {
            "issuer": issuer,
            "jwks_uri": f"{issuer}/jwks",
            "authorization_endpoint": f"{issuer}/authorize",
            "token_endpoint": f"{issuer}/token",
        }
        payload = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """Keep the test output quiet."""


@dataclass(frozen=True)
class UntrustedServer:
    """
    A local HTTPS server with a self-signed certificate.

    :param url: The server's base URL.
    :param cert_path: Its certificate (PEM), which is its own CA.
    """

    url: str
    cert_path: Path


@pytest.fixture
def untrusted_server(tmp_path: Path) -> Iterator[UntrustedServer]:
    """
    Serve a discovery document with an untrusted certificate.

    :param tmp_path: Pytest temporary directory.
    :returns: The server's URL and certificate path.
    """
    cert_path, key_path = write_self_signed(tmp_path)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), _JsonHandler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield UntrustedServer(
            f"https://127.0.0.1:{server.server_address[1]}", cert_path
        )
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def untrusted_https(untrusted_server: UntrustedServer) -> str:
    """
    Return the base URL of :func:`untrusted_server`.

    :param untrusted_server: The server.
    :returns: Its base URL.
    """
    return untrusted_server.url


@pytest.fixture
def trusting_context(untrusted_server: UntrustedServer) -> ssl.SSLContext:
    """
    Build a verifying context that trusts the server's certificate.

    :param untrusted_server: The server.
    :returns: The context, with the certificate as an extra CA.
    """
    return outbound_ssl_context(True, (untrusted_server.cert_path,))


@pytest.mark.parametrize(
    ("tls_verify", "trusted", "status"),
    [(True, False, 503), (False, False, 503), (True, True, 302)],
    ids=["untrusted", "verification-off", "extra-ca"],
)
def test_sign_in_trusts_only_known_authorities(
    test_settings: Settings,
    untrusted_server: UntrustedServer,
    tls_verify: bool,
    trusted: bool,
    status: int,
) -> None:
    """Ensure sign-in needs the CA, and no setting turns the check off."""
    settings = test_settings.model_copy(
        update={
            "oidc_issuer": untrusted_server.url,
            "tls_verify": tls_verify,
            "extra_ca_certs": (untrusted_server.cert_path,) if trusted else (),
        }
    )
    client = https_client(create_app(settings))

    response = client.get("/auth/login", follow_redirects=False)

    assert response.status_code == status


async def test_gitlab_rejects_untrusted_certificate(
    untrusted_https: str,
) -> None:
    """Ensure the GitLab client fails on an untrusted certificate."""
    async with open_client(untrusted_https, "token") as client:
        with pytest.raises(httpx.ConnectError):
            await client.get("version")


async def test_gitlab_skips_verification_when_disabled(
    untrusted_https: str,
) -> None:
    """Ensure an unverified context reaches GitLab anyway."""
    async with open_client(
        untrusted_https, "token", ssl_context=outbound_ssl_context(False)
    ) as client:
        response = await client.get("version")

    assert response.status_code == 200


async def test_gitlab_trusts_extra_ca(
    untrusted_https: str, trusting_context: ssl.SSLContext
) -> None:
    """Ensure the GitLab client succeeds when the CA is an extra CA."""
    async with open_client(
        untrusted_https, "token", ssl_context=trusting_context
    ) as client:
        response = await client.get("version")

    assert response.status_code == 200
