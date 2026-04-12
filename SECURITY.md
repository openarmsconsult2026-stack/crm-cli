# Security

## Reporting a vulnerability

Please email **openarmsconsult2026@gmail.com** with the subject
`security: crm-cli` rather than opening a public issue.

Security issues get first-response within 72 hours.

## Threat model

crm-cli is a **single-operator local tool**. It is not a multi-tenant service.
The only user is the person running the binary on their own machine.

**Trust boundary:** the local user. There is no network surface, no server,
no authentication, and no inter-process communication. The only way to read
or mutate data is to have file-level access to the SQLite database, which is
no weaker than any other file on the user's disk.

**What's sensitive:**
- The SQLite database file (`~/.crm-cli/crm.db` by default) may contain PII
  about the user's own sales leads. It is the user's responsibility to secure
  the file (disk encryption, backups, etc.) the way they secure any other
  personal data file.

**What's NOT sensitive:**
- The source code: zero secrets, stdlib-only, no embedded credentials
- The test data: tests use `tmp_path` fixtures, never touch real DBs

## Secret handling

- The project has **no API keys, tokens, or credentials** anywhere in source
  or history — it is a pure stdlib Python CLI with zero external services
- Pre-commit `gitleaks` scan runs on every commit (see `.gitleaks.toml`)
- CI runs `gitleaks` on every push and pull request
- GitHub's native secret scanning is also enabled for this public repo

## Dependencies

This package has **zero runtime dependencies** — only Python's standard
library is imported. Development dependencies (`pytest`, `ruff`, `mypy`) are
tracked via Dependabot for weekly updates.

## Known limitations

- **No input sanitization against SQL injection** — parameterized queries are
  used everywhere (`conn.execute(sql, (params,))`), so user input is never
  interpolated into query strings. If you find a place where it is, that's a
  bug — please report it.
- **No encryption at rest** — the SQLite file is stored in plaintext. If your
  threat model requires at-rest encryption, use full-disk encryption (FileVault,
  LUKS, etc.) on the host system.
- **ANSI color codes assume a terminal** — if you pipe output to a file, you
  will see raw escape sequences. This is deliberate; filter through `sed` or
  `cat -v` if needed.
