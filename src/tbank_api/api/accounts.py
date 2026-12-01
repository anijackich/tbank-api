from decimal import Decimal
from typing import Any

from tbank_api.api.caller import ApiCaller
from tbank_api.api.payload import as_list, require_list
from tbank_api.errors import NoSourceAccount
from tbank_api.models.accounts import Account, AccountType
from tbank_api.models.common import JsonObject, Period
from tbank_api.models.payments import SourceAccount
from tbank_api.protocol import endpoints as ep


class AccountsApi:
    """Bank accounts, their balances and requisites. Available as `TBankClient.accounts`."""

    def __init__(self, caller: ApiCaller) -> None:
        self._caller = caller

    async def all(self) -> list[Account]:
        """List all accounts of the user with balances and attached cards."""
        data = await self._caller.get_json(ep.ACCOUNTS)
        items = require_list(data, ep.ACCOUNTS, 'accounts')
        return [Account.model_validate(item) for item in items]

    async def details(self, account_id: str) -> JsonObject:
        """Fetch the full account card as returned by the bank.

        Args:
            account_id: Account to describe.
        """
        data = await self._caller.get_json(ep.ACCOUNT_DETAILS, query={'id': account_id})
        return data if isinstance(data, dict) else {}

    async def requisites(
        self, account_id: str, currencies: tuple[str, ...] = ('RUB',)
    ) -> list[JsonObject]:
        """Fetch bank requisites of an own account.

        Args:
            account_id: Account to describe.
            currencies: Currency codes to request; the bank returns one entry per currency.
        """
        query = {'account': [f'{account_id};{currency}' for currency in currencies]}
        return as_list(await self._caller.get_json(ep.ACCOUNT_REQUISITES, query=query))

    async def statements(self, account_id: str, period: Period) -> Any:
        """List account statements issued since the start of `period`, newest first.

        Args:
            account_id: Account to read.
            period: Only its start is used.
        """
        query = {'account': account_id, 'dateFrom': str(period.start_ms), 'itemsOrder': 'desc'}
        return await self._caller.get_json(ep.STATEMENTS, query=query)

    async def statement_exists(self, account_id: str) -> Any:
        """Check whether the bank has a statement for the account.

        Args:
            account_id: Account to check.
        """
        return await self._caller.get_json(ep.STATEMENT_EXIST, query={'account': account_id})

    async def full_debt_amount(self, account_id: str) -> Any:
        """Fetch the amount needed to close a credit account in full.

        Args:
            account_id: Credit account.
        """
        return await self._caller.get_json(ep.FULL_DEBT_AMOUNT, query={'account': account_id})

    async def payment_sources(self, *, include_credit: bool = True) -> list[SourceAccount]:
        """List RUB accounts with a positive balance that can fund a payment.

        Args:
            include_credit: Also return credit-card accounts, after all debit ones.

        Returns:
            Debit accounts first, then credit ones, each group in the bank's order.
        """
        debit: list[SourceAccount] = []
        credit: list[SourceAccount] = []
        for account in await self.all():
            balance = account.balance.value if account.balance else Decimal(0)
            if not account.is_rub or balance <= 0:
                continue
            if account.account_type == AccountType.CURRENT:
                debit.append(
                    SourceAccount(
                        id=account.id, name=account.name, balance=balance, is_credit=False
                    )
                )
            elif include_credit and account.account_type == AccountType.CREDIT:
                credit.append(
                    SourceAccount(
                        id=account.id, name=account.name, balance=balance, is_credit=True
                    )
                )
        return debit + credit

    async def default_source(self) -> str:
        """Pick the account a payment is charged to when none is given.

        Returns:
            The id of the first RUB current account with a positive balance.
            A credit account is never chosen implicitly.

        Raises:
            NoSourceAccount: No such account exists.
        """
        sources = await self.payment_sources(include_credit=False)
        if not sources:
            raise NoSourceAccount('no RUB current account with a positive balance')
        return sources[0].id
