# crm-cli

A single-operator sales pipeline tracker for the terminal. One SQLite file.
Eight subcommands. Zero external dependencies.

![CI](https://github.com/openarmsconsult2026-stack/crm-cli/actions/workflows/ci.yml/badge.svg)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

```text
$ crm stats

PIPELINE STATISTICS
================================================================================

Total Leads: 90
Clients: 6 (6.7% conversion)

Pipeline Breakdown:
  Prospected                45 ( 50.0%)  █████████████████████████
  Emailed                   22 ( 24.4%)  ████████████
  Replied                    9 ( 10.0%)  █████
  Call Scheduled             5 (  5.6%)  ██
  Client                     6 (  6.7%)  ███
  Declined                   3 (  3.3%)  █
```

## Why this exists

I run a one-person marketing agency. I tried Pipedrive for a week. I tried
HubSpot's free tier for a day. I kept bouncing off "Add Your First Deal"
wizards, 14-step onboarding flows, and OAuth screens I didn't need. What I
actually wanted was the output of `crm stats` every morning and the ability
to type `crm add "Ringo's Auto" --email ringo@ringos.test` in under two
seconds.

So I wrote this. It does exactly what I need and nothing else. No web UI,
no sync, no integrations, no signup. The entire "backend" is a single
SQLite file at `~/.crm-cli/crm.db`.

If you're a solo operator who lives in the terminal and wants a CRM that
boots in 12ms, this is for you. If you need collaboration, multi-user auth,
or an API — use HubSpot.

## Install

```bash
pip install --user .
# or: pipx install .
```

Now `crm` is on your PATH.

## Usage

```bash
# add a lead
crm add "Acme Co" --email ceo@acme.test --status prospected --notes "warm intro from Jane"

# see the whole pipeline, grouped by stage
crm pipeline

# one-line table view, filter by stage
crm list --status emailed

# log an interaction
crm log 7 email_sent "Sent touch #2. Referenced their recent launch."

# see everything for one lead
crm history 7

# who needs a follow-up? (emailed + silent for 5+ days)
crm followup

# who needs a follow-up with a custom threshold?
crm followup --days 14

# move a lead forward
crm update 7 --status replied

# end-of-week snapshot
crm stats
```

Eight subcommands, one help page (`crm --help` or `crm <subcommand> --help`).

## Lead state machine

Every lead lives in exactly one of six states. The stage ordering matters
— the `pipeline` command prints them in this exact sequence, and the status
histogram in `stats` uses the same order so your pipeline health reads
left-to-right like a funnel.

```text
prospected ──► emailed ──► replied ──► call_scheduled ──► client
                                                     │
                                                     └─► declined
```

`status` is a plain TEXT column, not an enum, because SQLite doesn't have
real enums and I wanted to stay stdlib-only. The argparse `choices=`
constraint is the only guardrail keeping invalid states out, and that's
been good enough for 90+ leads so far.

## Why it's interesting (the technical stuff)

A couple of deliberate choices that are worth calling out:

1. **Zero runtime dependencies.** `import sqlite3, argparse, datetime,
   textwrap, pathlib` — that's the whole imports section. No Click, no
   Typer, no Rich, no ORM, no migrations framework. Argparse is ugly but
   it's in the stdlib, and for 8 subcommands with maybe 4 flags each, it's
   fine. Rich would be nicer for the tables, but I didn't want to take a
   dependency for prettier bars.

2. **CRM_DB env var override.** The db path is `~/.crm-cli/crm.db` by
   default but every test sets `CRM_DB=<tmp>` via a pytest fixture with
   `autouse=True`, which means there is literally no way a test can
   accidentally mutate my real pipeline. I learned this the hard way in a
   previous life.

3. **Idempotent schema creation on every `get_db()` call.** No
   migration system, no `alembic`, no `crm init` command. The first call
   creates the tables, subsequent calls are no-ops (`CREATE TABLE IF NOT
   EXISTS`). When I need to add a column, I'll add a column — until then,
   this is the minimum viable persistence layer.

4. **Parameterized SQL everywhere.** Every query uses `?` placeholders, no
   string interpolation, no f-strings in SQL. This matters because `notes`
   can contain arbitrary text (including quotes and SQL fragments you'd
   expect from copy-pasting a customer email) and I don't want to think
   about SQL injection every time I type a comment.

5. **ANSI color as a first-class feature, not a library.** Six states, six
   colors, hardcoded at the top of the file. `\033[92m` is green, every
   time. The `colorize()` helper is 3 lines. A library would be 20 KB and
   a transitive dependency tree.

See [`src/crm_cli/cli.py`](./src/crm_cli/cli.py) for the whole thing —
~420 lines including the argparse boilerplate and docstrings.

## Development

```bash
pip install -e ".[dev]"
pytest         # run the tests (they use a temp DB, not yours)
ruff check .   # lint
mypy src/crm_cli  # typecheck (non-strict)
```

The test suite uses `tmp_path` and `monkeypatch.setenv("CRM_DB", ...)` with
`autouse=True` — the same discipline I mentioned above. Running `pytest`
cannot under any circumstances touch your real CRM database.

## Security

- **Zero secrets.** No API keys, no tokens, no credentials anywhere in the
  source or history. `gitleaks` runs on every commit (pre-commit hook) and
  every push (GitHub Actions). GitHub's native secret scanning is enabled
  for this public repo.
- **Threat model:** single-operator local tool. The trust boundary is the
  local user. See [SECURITY.md](./SECURITY.md) for the full write-up.
- **Reporting issues:** email `openarmsconsult2026@gmail.com` with subject
  `security: crm-cli` instead of opening a public issue.

## License

[MIT](./LICENSE).
