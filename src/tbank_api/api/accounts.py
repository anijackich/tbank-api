from decimal import Decimal
from typing import Any

from tbank_api.api.caller import ApiCaller
from tbank_api.api.payload import as_list
from tbank_api.errors import ApiError
from tbank_api.models.accounts import Account, AccountType
from tbank_api.models.common import JsonObject, Period
from tbank_api.models.payments import SourceAccount
from tbank_api.protocol import endpoints as ep


class AccountsApi:
    def __init__(self, caller: ApiCaller) -> None:
        self._caller = caller

    async def all(self) -> list[Account]:
        data = await self._caller.get_json(ep.ACCOUNTS)
        return [Account.model_validate(item) for item in as_list(data, 'accounts')]

    async def details(self, account_id: str) -> JsonObject:
        data = await self._caller.get_json(ep.ACCOUNT_DETAILS, query={'id': account_id})
        return data if isinstance(data, dict) else {}

    async def requisites(
        self, account_id: str, currencies: tuple[str, ...] = ('RUB',)
    ) -> list[JsonObject]:
        query = {'account': [f'{account_id};{currency}' for currency in currencies]}
        return as_list(await self._caller.get_json(ep.ACCOUNT_REQUISITES, query=query))


    async def statements(self, account_id: str, period: Period) -> Any:
        query = {'account': account_id, 'dateFrom': str(period.start_ms), 'itemsOrder': 'desc'}
        return await self._caller.get_json(ep.STATEMENTS, query=query)

    async def statement_exists(self, account_id: str) -> Any:
        return await self._caller.get_json(ep.STATEMENT_EXIST, query={'account': account_id})

    async def full_debt_amount(self, account_id: str) -> Any:
        return await self._caller.get_json(ep.FULL_DEBT_AMOUNT, query={'account': account_id})

    async def payment_sources(self, *, include_credit: bool = True) -> list[SourceAccount]:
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
        sources = await self.payment_sources(include_credit=False)
        if not sources:
            raise ApiError('NO_SOURCE_ACCOUNT', 'no RUB current account with a positive balance')
        return sources[0].id
