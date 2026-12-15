# ruff: noqa: E501  (pinned output is verbatim, not wrapped)
"""Golden tests: the `adriano` CLI surface (no database needed)."""

import io
from pathlib import Path

import pytest

from app.cli import main
from app.config import Settings
from tests._golden.config_cli.test_catalog_loading import VALID

COMMANDS = "{check-config,poll,runner,seed-synthetic,migrate,serve}"

TOP_HELP = f"""\
usage: adriano [-h]
               {COMMANDS} ...

adriano ADR catalog administration

positional arguments:
  {COMMANDS}
    check-config        validate catalog.yaml and print its status
    poll                poll one namespace's source registrations now
    runner              run one namespace's ingest runner until stopped
    seed-synthetic      seed a deterministic synthetic ADR corpus (dev/bench
                        only)
    migrate             apply the database migrations (advisory-locked)
    serve               migrate (unless ADRIANO_MIGRATE_ON_START=false), then
                        run the web server

options:
  -h, --help            show this help message and exit
"""

HELP = {
    "check-config": """\
usage: adriano check-config [-h] [--namespace ID]

options:
  -h, --help      show this help message and exit
  --namespace ID  check what a runner of this namespace needs
""",
    "poll": """\
usage: adriano poll [-h] --namespace ID [--source ID]

options:
  -h, --help      show this help message and exit
  --namespace ID  the namespace
  --source ID     poll only this registration
""",
    "runner": """\
usage: adriano runner [-h] --namespace ID

options:
  -h, --help      show this help message and exit
  --namespace ID  the namespace
""",
    "migrate": """\
usage: adriano migrate [-h]

options:
  -h, --help  show this help message and exit
""",
    "serve": """\
usage: adriano serve [-h]

options:
  -h, --help  show this help message and exit
""",
}


@pytest.fixture(autouse=True)
def _width(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the help width."""
    monkeypatch.setenv("COLUMNS", "80")


def with_catalog(
    tmp_path: Path, settings: Settings, text: str | None
) -> Settings:
    """
    Point the settings at a catalog file (not written when *text* is None).

    :param tmp_path: Temporary directory.
    :param settings: Test settings.
    :param text: Catalog YAML or ``None``.
    :returns: Updated settings.
    """
    path = tmp_path / "catalog.yaml"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    return settings.model_copy(update={"config_file": str(path)})


def help_of(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> tuple[int, str]:
    """
    Run ``--help`` and return exit code and stdout.

    :param argv: Arguments.
    :param capsys: Capture fixture.
    :returns: Exit code and stdout.
    """
    with pytest.raises(SystemExit) as exc:
        main(argv)
    return int(exc.value.code or 0), capsys.readouterr().out


def test_top_level_help(capsys: pytest.CaptureFixture[str]) -> None:
    """Ensure the subcommand list is exactly this, in this order."""
    code, out = help_of(["--help"], capsys)

    assert code == 0
    assert out == TOP_HELP


@pytest.mark.parametrize("command", sorted(HELP))
def test_subcommand_help(
    command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ensure each subcommand's --help text is stable."""
    code, out = help_of([command, "--help"], capsys)

    assert code == 0
    assert out == HELP[command]


def test_no_command_prints_help_to_stderr_and_exits_2(
    test_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ensure `adriano` alone is a usage error."""
    code = main([], settings=test_settings)

    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert captured.err == TOP_HELP


def test_unknown_command_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    """Ensure an unknown command is an argparse error with exit code 2."""
    with pytest.raises(SystemExit) as exc:
        main(["frobnicate"])

    assert exc.value.code == 2
    assert "invalid choice: 'frobnicate'" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["poll", "runner"])
def test_namespace_is_required(
    command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ensure poll and runner require --namespace."""
    with pytest.raises(SystemExit) as exc:
        main([command])

    assert exc.value.code == 2
    assert (
        f"adriano {command}: error: the following arguments are "
        "required: --namespace" in capsys.readouterr().err
    )


def test_check_config_good(
    tmp_path: Path,
    test_settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Ensure a valid file prints the summary and exits 0."""
    settings = with_catalog(tmp_path, test_settings, VALID)
    out = io.StringIO()

    code = main(["check-config"], settings=settings, out=out)

    path = settings.config_file
    assert code == 0
    assert (
        out.getvalue()
        == f"""\
Configuration file: {path} (ok)
Namespaces (1):
  ns: NS (2 sources; policy: global v1)
    access: read: admin, r, rev; operate: admin; public=false
Access on every namespace: read: admin, rev; operate: admin
Approval policies (1):
  global v1, required=true
Registrations (2):
  fs [filesystem] (namespace: ns) enabled (intake: poll; ref: local)
  gl [gitlab] (namespace: ns) enabled (intake: poll, push; ref: @project-default)
Problems (2):
  warning: sources[1] (gl): push token env var PT is not set
  warning: sources[1] (gl): push intake is enabled but no push token is set; every push is refused
Authentication: dev
"""
    )


def test_check_config_errors_exit_1(
    tmp_path: Path, test_settings: Settings
) -> None:
    """Ensure an error-severity problem makes check-config exit 1."""
    settings = with_catalog(tmp_path, test_settings, "{}\n")
    out = io.StringIO()

    code = main(["check-config"], settings=settings, out=out)

    assert code == 1
    assert (
        out.getvalue()
        == f"""\
Configuration file: {settings.config_file} (ok)
Namespaces (0):
Access on every namespace: read: -; operate: -
Approval policies (0):
Registrations (0):
Problems (3):
  error: approval_policies: no approval policies are configured; every record needs approval and decisions are refused
  error: namespaces: no namespaces are configured; no source can be registered
  warning: sources: no sources are configured
Authentication: dev
"""
    )


def test_check_config_missing_file_exits_1(
    tmp_path: Path, test_settings: Settings
) -> None:
    """Ensure a missing file is printed as such and exits 1."""
    settings = with_catalog(tmp_path, test_settings, None)
    out = io.StringIO()

    code = main(["check-config"], settings=settings, out=out)

    path = settings.config_file
    assert code == 1
    assert (
        out.getvalue()
        == f"""\
Configuration file: {path} (missing)
Namespaces (0):
Access on every namespace: read: -; operate: -
Approval policies (0):
Registrations (0):
Problems (1):
  error: {path}: configuration file {path} not found; copy catalog.example.yaml or set ADRIANO_CONFIG_FILE
Authentication: dev
"""
    )


def test_check_config_namespace_secrets(
    tmp_path: Path,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure --namespace reports secrets by name and exits per presence."""
    settings = with_catalog(tmp_path, test_settings, VALID)
    monkeypatch.delenv("TOK", raising=False)
    out = io.StringIO()
    assert (
        main(["check-config", "--namespace", "ns"], settings=settings, out=out)
        == 1
    )
    assert "    secrets: TOK (NOT SET)\n" in out.getvalue()
    assert "    secrets: none needed\n" in out.getvalue()

    monkeypatch.setenv("TOK", "x")
    out = io.StringIO()
    assert (
        main(["check-config", "--namespace", "ns"], settings=settings, out=out)
        == 0
    )
    assert "    secrets: TOK (set)\n" in out.getvalue()
    assert "Namespace: ns (NS)\n" in out.getvalue()
