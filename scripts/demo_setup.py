#!/usr/bin/env python3
"""
Create the spaces of the local demo.

Usage: scripts/demo_setup.py BASE_URL TOKEN_FILE

Signs in as the test user ``operator`` (deploy/demo) and creates the demo
spaces with their roles, sources and push tokens through the public API.
It waits until each source is read. What exists already stays as it is,
so the script can run again. The push tokens are written to TOKEN_FILE,
because Adriano shows a token only once. Needs the Python standard library
only.
"""

import json
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from demo_sign_in import SESSION_COOKIE, sign_in

#: The spaces, with the roles of the test users and what each may do. The
#: folders are those of deploy/demo/runner.toml.
SPACES = [
    {
        "slug": "platform",
        "name": "Platform engineering",
        "visibility": "public",
        "roles": {"adr-reviewer": ["read", "review"], "reader": ["read"]},
        # The central one first: it holds a UUID that both contain.
        "folders": ["central", "platform"],
    },
    {
        "slug": "payments",
        "name": "Payments",
        "visibility": "members",
        "roles": {"adr-reviewer": ["read", "review"]},
        "folders": ["payments"],
    },
]
#: The sources that get a push token.
PUSHED = ("platform", "payments")
TOKEN_NAME = "demo"


class Api:
    """
    The API of Adriano, as one signed-in user.

    :param base_url: Address of Adriano.
    :param user: Name of the test user.
    """

    def __init__(self, base_url: str, user: str) -> None:
        self._base = f"{base_url}/api/v1"
        self._headers = {
            "Cookie": f"{SESSION_COOKIE}={sign_in(base_url, user)}",
            "Content-Type": "application/json",
            "X-CSRF-Protection": "1",
        }

    def __call__(self, method: str, path: str, body: object = None) -> object:
        """
        Send one request.

        :param method: The HTTP method.
        :param path: The path below ``/api/v1``.
        :param body: What to send as JSON.
        :returns: The decoded answer, ``None`` without one.
        :raises HTTPError: If the answer is an error.
        """
        data = None if body is None else json.dumps(body).encode()
        request = Request(self._base + path, data, self._headers, method=method)
        with urlopen(request, timeout=30) as response:
            text = response.read()
        return json.loads(text) if text else None


def create_space(api: Api, space: dict) -> None:
    """
    Create one space with its settings, roles and sources.

    :param api: The API.
    :param space: An entry of :data:`SPACES`.
    """
    path = f"/spaces/{space['slug']}"
    known = {item["slug"] for item in api("GET", "/spaces")}
    if space["slug"] not in known:
        api(
            "POST",
            "/spaces",
            {"slug": space["slug"], "name": space["name"], "description": ""},
        )
        api(
            "PUT",
            path,
            {
                "name": space["name"],
                "description": "",
                "accepts_shared_runners": True,
                "visibility": space["visibility"],
                "approval_required": True,
                "allow_self_approval": False,
            },
        )
        # Whoever creates a space may review, too. The demo has a reviewer.
        api(
            "PUT",
            f"{path}/members/{api('GET', '/me')['id']}",
            {"permissions": ["manage", "read"]},
        )
    for role, permissions in space["roles"].items():
        api("PUT", f"{path}/roles", {"role": role, "permissions": permissions})
    names = {item["name"] for item in api("GET", f"{path}/sources")}
    for folder in space["folders"]:
        if folder not in names:
            api(
                "POST",
                f"{path}/sources",
                {
                    "adapter": "folder",
                    "name": folder,
                    "settings": {"folder": folder, "path": "doc/decisions"},
                },
            )
            wait_for_sources(api)


def create_tokens(api: Api, file: Path) -> None:
    """
    Make sure that the file holds a working push token per pushed source.

    :param api: The API.
    :param file: Where the tokens are kept, as shell variables.
    """
    kept = dict(
        line.split("=", 1)
        for line in (file.read_text().splitlines() if file.exists() else [])
        if "=" in line
    )
    for source in api("GET", "/sources"):
        if source["name"] not in PUSHED:
            continue
        path = f"/spaces/{source['space']}/sources/{source['id']}/push-tokens"
        name = f"ADRIANO_PUSH_TOKEN_{source['name'].upper()}"
        # The end of a token's file entry names its id on the server.
        existing = {item["id"]: item for item in api("GET", path)}
        token, _, token_id = kept.get(name, "").partition(" # ")
        if token and token_id in existing:
            continue
        for old in existing.values():
            if old["name"] == TOKEN_NAME:
                api("DELETE", f"{path}/{old['id']}")
        created = api("POST", path, {"name": TOKEN_NAME})
        kept[name] = f"{created['token']} # {created['id']}"
    file.touch(mode=0o600)
    file.write_text("".join(f"{key}={kept[key]}\n" for key in sorted(kept)))


def wait_for_sources(api: Api, seconds: int = 120) -> None:
    """
    Wait until every source was read once.

    :param api: The API.
    :param seconds: How long to wait at most.
    :raises ValueError: If a source fails or takes too long.
    """
    until = time.monotonic() + seconds
    while True:
        sources = api("GET", "/sources")
        failed = [s["name"] for s in sources if s["last_status"] == "failed"]
        if failed:
            raise ValueError(f"could not read the sources: {failed}")
        if all(s["last_success_at"] for s in sources):
            return
        if time.monotonic() > until:
            raise ValueError("the sources were not read in time")
        time.sleep(1)


def main() -> int:
    """
    Run the script.

    :returns: Process exit code (0, 1 when a step failed).
    """
    if len(sys.argv) != 3:
        print("usage: demo_setup.py BASE_URL TOKEN_FILE", file=sys.stderr)
        return 2
    try:
        api = Api(sys.argv[1].rstrip("/"), "operator")
        for space in SPACES:
            create_space(api, space)
        create_tokens(api, Path(sys.argv[2]))
    except HTTPError as exc:
        print(f"error: {exc.url}: {exc.read().decode()}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print("The demo spaces are ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
