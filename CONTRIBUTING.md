# Contributing

Thanks for your interest in improving `tbank-api`.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/anijackich/tbank-api
cd tbank-api
uv sync
uv run pre-commit install
```

## Checks

Every change must pass the same checks as CI:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest
```

The minimum supported Python is 3.12; CI tests every supported version.

## Tests and data

- Tests never call the real bank. HTTP is mocked with [respx](https://lundberg.github.io/respx/).
- Fixtures in `tests/fixtures` are scrubbed captures: keep the response shape, replace every
  phone, name, id, amount, token and account or card number with made-up values.
- Never commit a session file, tokens or real personal data.

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
fix(payments): make idempotency keys unique within a millisecond
```

Types: `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `build`, `ci`, `chore`.
Scopes follow the package layout: `api`, `auth`, `payments`, `protocol`, `transport`,
`models`, `security`.

## Pull requests

- Keep a pull request focused on one change.
- Add or update tests for any behaviour change.
- Add an entry under `Unreleased` in `CHANGELOG.md` for user-visible changes.
- The public API is what `tbank_api` exports in `__all__`; call out any change to it.

## Security

Report vulnerabilities privately, see [SECURITY.md](SECURITY.md).
