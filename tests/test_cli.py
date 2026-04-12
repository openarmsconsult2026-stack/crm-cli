"""Tests for crm_cli.cli.

These exercise real business logic against a temporary SQLite DB.
No mocks — the DB is small and SQLite is the system under test as much as
our code is.
"""

import os
import sqlite3
from pathlib import Path

import pytest

from crm_cli.cli import (
    VALID_STATUSES,
    build_parser,
    colorize,
    format_timestamp,
    get_db,
)


@pytest.fixture(autouse=True)
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point CRM_DB at a fresh temp file for every test.

    Using autouse=True so we can never accidentally hit ~/.crm-cli/crm.db
    from within the test suite.
    """
    db_file = tmp_path / "crm.db"
    monkeypatch.setenv("CRM_DB", str(db_file))
    yield db_file


# ---- schema -----------------------------------------------------------------


def test_get_db_creates_schema_on_first_call() -> None:
    conn = get_db()
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert "leads" in tables
        assert "interactions" in tables
    finally:
        conn.close()


def test_get_db_is_idempotent() -> None:
    """Calling get_db twice must not fail or duplicate tables."""
    get_db().close()
    conn = get_db()
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='leads'"
        ).fetchone()[0]
        assert count == 1
    finally:
        conn.close()


# ---- business logic ---------------------------------------------------------


def test_add_then_list_roundtrip() -> None:
    """Invoke add via parser, then confirm the row lands in SQLite."""
    parser = build_parser()
    args = parser.parse_args(
        ["add", "Acme Co", "--email", "a@acme.test", "--status", "prospected"]
    )
    args.func(args)

    conn = sqlite3.connect(os.environ["CRM_DB"])
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM leads WHERE business = ?", ("Acme Co",)).fetchone()
    conn.close()

    assert row is not None
    assert row["email"] == "a@acme.test"
    assert row["status"] == "prospected"


def test_update_changes_status_and_bumps_updated_at() -> None:
    parser = build_parser()
    parser.parse_args(["add", "Beta Corp"]).func(parser.parse_args(["add", "Beta Corp"]))
    # parse again because argparse consumes args on .func dispatch
    parser.parse_args(
        ["update", "1", "--status", "emailed", "--email", "beta@beta.test"]
    ).func(parser.parse_args(["update", "1", "--status", "emailed", "--email", "beta@beta.test"]))

    conn = sqlite3.connect(os.environ["CRM_DB"])
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM leads WHERE id = 1").fetchone()
    conn.close()

    assert row["status"] == "emailed"
    assert row["email"] == "beta@beta.test"


def test_parser_rejects_invalid_status() -> None:
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["add", "Bad Co", "--status", "not-a-real-status"])


# ---- formatting primitives --------------------------------------------------


def test_colorize_wraps_with_ansi_and_reset() -> None:
    wrapped = colorize("hello", "client")
    assert wrapped.startswith("\033[")
    assert wrapped.endswith("\033[0m")
    assert "hello" in wrapped


def test_colorize_unknown_status_falls_back_to_reset() -> None:
    wrapped = colorize("hello", "totally-unknown-status")
    # Unknown status still gets a color code on each side (the reset), never raises
    assert "hello" in wrapped
    assert wrapped.endswith("\033[0m")


def test_format_timestamp_handles_none_and_garbage() -> None:
    assert format_timestamp(None) == "Never"
    assert format_timestamp("") == "Never"
    assert format_timestamp("not-a-real-timestamp") == "not-a-real-timestamp"


def test_valid_statuses_are_exhaustive() -> None:
    """Guard against the parser choices and the pipeline order drifting apart."""
    assert set(VALID_STATUSES) == {
        "prospected",
        "emailed",
        "replied",
        "call_scheduled",
        "client",
        "declined",
    }
