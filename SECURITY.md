# Security Policy

## Supported versions

Only the latest release receives security fixes while the project is in `0.x`.

## Reporting a vulnerability

Do not open a public issue. Report privately via
[GitHub Security Advisories](https://github.com/anijackich/tbank-api/security/advisories/new).

Include the affected version, the impact and the minimal steps to reproduce.
Reports are handled on a best-effort basis; you will be credited in the advisory unless you
ask otherwise.

**Never include real secrets or personal data**, in a report or anywhere else:
session files, access or refresh tokens, `sessionid`, SMS codes, passwords, PINs,
phone, card or account numbers. Replace them with made-up values.

## Scope

In scope: flaws in this library, for example leaking tokens or personal data to logs or
errors, weakened TLS verification, insecure session storage, or a payment executed
without the caller's intent.

Out of scope: vulnerabilities in T-Bank's own services and applications. Report those to
the bank directly.
