#!/usr/bin/env python3
"""
Sign in to a local Adriano as a test user of the demo.

Usage: scripts/demo_sign_in.py BASE_URL USER

Walks through the sign-in page of the demo's identity provider
(deploy/demo/identity-provider.yaml) like a browser and prints the value
of the session cookie. USER is ``reader``, ``reviewer``, ``operator`` or
``admin``. Needs the Python standard library only.
"""

import re
import sys
from email.message import Message
from html import unescape
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin
from urllib.request import HTTPRedirectHandler, Request, build_opener

SESSION_COOKIE = "__Host-adriano-session"


class _NoRedirect(HTTPRedirectHandler):
    """Hands every redirect to the caller, who needs its cookies."""

    def redirect_request(self, *_args: object) -> None:
        """
        Refuse to follow a redirect.

        :returns: Nothing, so that the redirect is raised as an error.
        """


_OPENER = build_opener(_NoRedirect)


def _fetch(
    url: str, form: dict[str, str] | None = None, cookie: str = ""
) -> tuple[Message, str]:
    """
    Send one request.

    :param url: The address.
    :param form: Fields to post; a GET request without them.
    :param cookie: Value of the ``Cookie`` header.
    :returns: The response headers and the text.
    :raises HTTPError: If the answer is an error.
    """
    data = urlencode(form).encode() if form is not None else None
    request = Request(url, data, {"Cookie": cookie})
    try:
        with _OPENER.open(request, timeout=30) as response:
            return response.headers, response.read().decode()
    except HTTPError as answer:
        if answer.code >= 400:
            raise
        return answer.headers, ""


def _follow(
    url: str, stop: str, form: dict[str, str] | None = None
) -> tuple[str, str]:
    """
    Follow the redirects of an address.

    :param url: The address.
    :param stop: Start of the addresses that are not requested any more.
    :param form: Fields to post to *url*.
    :returns: The last address, and its text if it was requested.
    """
    headers, text = _fetch(url, form)
    while headers["Location"]:
        url = urljoin(url, headers["Location"])
        if url.startswith(stop):
            return url, ""
        headers, text = _fetch(url)
    return url, text


def _cookie(headers: Message, name: str) -> str:
    """
    Read a cookie that a response sets.

    :param headers: The response headers.
    :param name: The cookie's name.
    :returns: Its value.
    :raises ValueError: If the response does not set it.
    """
    for line in headers.get_all("Set-Cookie", []):
        found = re.match(rf"{re.escape(name)}=([^;]+)", line)
        if found:
            return found[1]
    raise ValueError(f"no cookie {name}: the sign-in failed")


def sign_in(base_url: str, user: str) -> str:
    """
    Sign in.

    :param base_url: Address of Adriano, such as ``http://localhost:8180``.
    :param user: Name of the test user.
    :returns: The value of the session cookie.
    :raises ValueError: If the sign-in does not succeed.
    """
    begin, _ = _fetch(f"{base_url}/auth/login")
    state = _cookie(begin, "__Host-adriano-sign-in")
    callback = f"{base_url}/auth/callback?"
    page, text = _follow(begin["Location"], callback)
    form = re.search(r'<form[^>]* action="([^"]+)"', text)
    if form is None:
        raise ValueError(f"no sign-in form at {page}")
    back, _ = _follow(
        urljoin(page, unescape(form[1])),
        callback,
        {"login": f"{user}@example.com", "password": "password"},
    )
    if not back.startswith(callback):
        raise ValueError(f"the identity provider refused {user!r}")
    done, _ = _fetch(back, cookie=f"__Host-adriano-sign-in={state}")
    return _cookie(done, SESSION_COOKIE)


def main() -> int:
    """
    Run the script.

    :returns: Process exit code (0, 1 when the sign-in failed).
    """
    if len(sys.argv) != 3:
        print("usage: demo_sign_in.py BASE_URL USER", file=sys.stderr)
        return 2
    try:
        print(sign_in(sys.argv[1].rstrip("/"), sys.argv[2]))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
