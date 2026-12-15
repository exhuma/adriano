"""
Golden tests: `adriano seed-synthetic` parsing (moves out of the CLI).

Only argument parsing; nothing here touches the database.
"""

import pytest

from app.cli import main

HELP = """\
usage: adriano seed-synthetic [-h] --records RECORDS --projects PROJECTS
                              --source-id SOURCE_ID [--seed SEED]
                              [--candidates-ratio CANDIDATES_RATIO]
                              [--decisions-ratio DECISIONS_RATIO] [--force]

options:
  -h, --help            show this help message and exit
  --records RECORDS     published records
  --projects PROJECTS   number of projects
  --source-id SOURCE_ID
                        target registration id (configured in catalog.yaml)
  --seed SEED           random seed (default 42)
  --candidates-ratio CANDIDATES_RATIO
                        share of identities with a competing candidate
                        (default 0.1)
  --decisions-ratio DECISIONS_RATIO
                        share of identities with a decision event (default
                        0.3)
  --force               seed even if the database name does not look like
                        dev/bench
"""


def test_help(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ensure the seed-synthetic help text is stable."""
    monkeypatch.setenv("COLUMNS", "80")
    with pytest.raises(SystemExit) as exc:
        main(["seed-synthetic", "--help"])

    assert exc.value.code == 0
    assert capsys.readouterr().out == HELP


def test_required_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    """Ensure records, projects and source-id are required."""
    with pytest.raises(SystemExit) as exc:
        main(["seed-synthetic"])

    assert exc.value.code == 2
    assert (
        "the following arguments are required: --records, --projects, "
        "--source-id" in capsys.readouterr().err
    )
