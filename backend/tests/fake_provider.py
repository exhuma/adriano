"""An identity provider for the tests, on a port of this machine."""

import base64
import hashlib
import json
import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa


class FakeProvider:
    """
    Signs its one user in without a password.

    :param issuer: Its address.
    :param profile: What its access tokens say about the user.
    """

    def __init__(self, issuer: str, profile: dict[str, Any]) -> None:
        """
        Create the signing key.

        :param issuer: Its address.
        :param profile: What its access tokens say about the user.
        """
        self.issuer = issuer
        self.profile = profile
        self._key = rsa.generate_private_key(65537, 2048)
        self._asked: dict[str, dict[str, str]] = {}

    def approve(self, address: str) -> dict[str, str]:
        """
        Act as the user who signs in at the provider.

        :param address: Where the application sent the browser.
        :returns: The query parameters of the way back.
        """
        asked = {k: v[0] for k, v in parse_qs(urlsplit(address).query).items()}
        code = secrets.token_urlsafe(8)
        self._asked[code] = asked
        return {"code": code, "state": asked["state"]}

    def get(self, path: str) -> dict[str, Any]:
        """
        Answer a GET request.

        :param path: ``/jwks`` or the discovery document.
        :returns: The JSON body.
        """
        if path == "/jwks":
            key = jwt.algorithms.RSAAlgorithm.to_jwk(
                self._key.public_key(), as_dict=True
            )
            return {"keys": [{**key, "kid": "one", "use": "sig"}]}
        return {
            "issuer": self.issuer,
            "authorization_endpoint": f"{self.issuer}/authorize",
            "token_endpoint": f"{self.issuer}/token",
            "jwks_uri": f"{self.issuer}/jwks",
        }

    def exchange(self, form: dict[str, str]) -> dict[str, str]:
        """
        Give the tokens for a code.

        :param form: The token request.
        :returns: The JSON body.
        """
        asked = self._asked.pop(form["code"])
        digest = hashlib.sha256(form["code_verifier"].encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
        assert asked["code_challenge"] == challenge
        assert asked["redirect_uri"] == form["redirect_uri"]
        return {
            "access_token": self._sign(aud="adriano", **self.profile),
            "id_token": self._sign(
                aud=asked["client_id"],
                sub=self.profile["sub"],
                nonce=asked["nonce"],
            ),
        }

    def _sign(self, **claims: Any) -> str:
        """
        Sign a token that is valid for an hour.

        :param claims: Its claims besides issuer and times.
        :returns: The token.
        """
        now = int(time.time())
        times = {"iss": self.issuer, "iat": now, "exp": now + 3600}
        return jwt.encode(
            {**times, **claims}, self._key, "RS256", headers={"kid": "one"}
        )


@contextmanager
def running(profile: dict[str, Any]) -> Iterator[FakeProvider]:
    """
    Serve a provider over HTTP.

    :param profile: What its access tokens say about the user.
    :returns: The provider, until the context ends.
    """

    class Handler(BaseHTTPRequestHandler):
        """Pass the requests on to the provider."""

        def do_GET(self) -> None:
            """Answer a GET request."""
            self._send(provider.get(self.path))

        def do_POST(self) -> None:
            """Answer a token request."""
            length = int(self.headers["Content-Length"])
            body = parse_qs(self.rfile.read(length).decode())
            self._send(provider.exchange({k: v[0] for k, v in body.items()}))

        def _send(self, answer: dict[str, Any]) -> None:
            """
            Send a JSON body.

            :param answer: The body.
            """
            body = json.dumps(answer).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: Any) -> None:
            """Keep the test output quiet."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    provider = FakeProvider(f"http://127.0.0.1:{server.server_port}", profile)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield provider
    finally:
        server.shutdown()
        server.server_close()
