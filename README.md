<div align="center">

# tbank-api

<em>Unofficial async Python client for the T-Bank (Т-Банк) personal mobile banking API.</em>

<a href="https://pypi.org/project/tbank-api/"><img src="https://img.shields.io/pypi/v/tbank-api?logo=pypi&logoColor=white" alt="PyPI"></a>
<a href="https://pypi.org/project/tbank-api/"><img src="https://img.shields.io/pypi/pyversions/tbank-api?logo=python&logoColor=white" alt="Python versions"></a>
<a href="https://github.com/anijackich/tbank-api/actions/workflows/ci.yml"><img src="https://github.com/anijackich/tbank-api/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
<a href="https://github.com/anijackich/tbank-api/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-22C55E" alt="License: MIT"></a>

<a href="https://github.com/anijackich/tbank-api#features"><strong>Features</strong></a> ·
<a href="https://github.com/anijackich/tbank-api#installation"><strong>Installation</strong></a> ·
<a href="https://github.com/anijackich/tbank-api#quickstart"><strong>Quickstart</strong></a> ·
<a href="https://github.com/anijackich/tbank-api#configuration"><strong>Configuration</strong></a>

</div>

---

> [!WARNING]
> This library can move real money. You are solely responsible for your account and the funds on it, including any losses, blocks or restrictions resulting from its use. The software is provided "as is", without warranty of any kind.
>
> Read the prepared payment before calling `execute`, and keep the session file private: it holds live tokens.

> [!NOTE]
> Not affiliated with, endorsed by, or sponsored by T-Bank. The protocol is reproduced and may change without notice.

## Features

- 🔐 **Login and sessions.** Log in by phone with an SMS code, password or PIN. Tokens renew automatically, session is saved to a file.
- 🏦 **Accounts.** Balances, attached cards, requisites and statements.
- 🧾 **Operations.** History for any period, optionally for a single account.
- 📊 **Spending analytics.** Total spending and income, broken down by category with shares.
- 💳 **Cards.** Spending limits and full card credentials.
- 📈 **Investments.** Brokerage portfolio, securities and operations.
- 🗂️ **Banking products.** Loans, subscriptions, autopayments, templates, financial health metrics and more.
- 📄 **Documents.** Bank documents and PDF payment receipts.
- 💸 **Payments.** Transfers by phone, inside T-Bank or to any bank via SBP. Transfers by requisites or invoice QR. Bill payments from the provider catalogue. Every payment is validated and its commission quoted before any money moves. SMS confirmation is supported.

## Installation

```sh
uv add tbank-api
```

## Quickstart

Log in once, the session is saved to the store:

```python
import asyncio

from tbank_api import FileSessionStore, LoginChallenge, TBankClient


async def main() -> None:
    async with TBankClient(store=FileSessionStore('~/.local/share/tbank/session.json')) as tbank:
        if not tbank.authenticated:
            flow = tbank.login()
            step = await flow.start('+79991234567')
            while isinstance(step, LoginChallenge):  # otp -> password -> pin
                step = await flow.submit(input(f'{step.step}: '))


if __name__ == '__main__':
    asyncio.run(main())
```

### Accounts

```python
for account in await tbank.accounts.all():
    if account.balance:
        print(
            account.name,
            account.balance.value,
            account.balance.currency.name,
        )
```

### Operations

```python
from tbank_api import Period

period = Period.last_days(30)

for operation in await tbank.operations.history(period):
    sign = '-' if operation.is_debit else '+'
    print(
        operation.time,
        sign,
        operation.amount.value,
        operation.description,
    )
```

### Transfer

```python
from decimal import Decimal

from tbank_api import AwaitingConfirmation, SbpTransfer

prepared = await tbank.payments.prepare(
    SbpTransfer(
        phone='+79991234567',
        amount=Decimal('100'),
        message='lunch',
    )
)
print(prepared.recipient, prepared.commission.value)

key = tbank.payments.new_idempotency_key()
result = await tbank.payments.execute(prepared, idempotency_key=key)

if isinstance(result, AwaitingConfirmation):
    result = await tbank.payments.confirm(result, input('SMS code: '))
```

## Configuration

`TBankSettings` reads `TBANK_*` environment variables:

| Variable | Default |
|---|---|
| `TBANK_PROXY` | none |
| `TBANK_TIMEOUT` | `30` |
| `TBANK_DEVICE__SCREEN_WIDTH`, `__SCREEN_HEIGHT` | `1260`, `2736` |
| `TBANK_DEVICE__LANGUAGE`, `__TIMEZONE_OFFSET_MINUTES` | `ru-CY`, `180` |
| `TBANK_DEVICE__MODEL` | `iPhone18,4` |
| `TBANK_DEVICE__LATITUDE`, `__LONGITUDE` | Moscow |

> [!TIP]
> The device values feed the bank's anti-fraud checks, set ones that describe your device.

## Development

```sh
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest
uv run pre-commit install
```

See [CONTRIBUTING.md](https://github.com/anijackich/tbank-api/blob/main/CONTRIBUTING.md) for the workflow and [SECURITY.md](https://github.com/anijackich/tbank-api/blob/main/SECURITY.md) for reporting vulnerabilities.

## Credits

- [icyberdeveloper/tbank-mcp](https://github.com/icyberdeveloper/tbank-mcp) — for the large work of reverse-engineering the T-Bank mobile protocol.
