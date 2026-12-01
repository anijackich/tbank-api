from datetime import date
from typing import Any, Final

from tbank_api.api.caller import ApiCaller
from tbank_api.api.payload import as_list
from tbank_api.models.common import JsonObject
from tbank_api.protocol import endpoints as ep

_ALL_OPERATIONS_LIMIT: Final = 200
_SECURITIES_SORT: Final = {
    'stocksSort': 'by_name',
    'stocksSortOrder': 'asc',
    'bondsSort': 'by_name',
    'bondsSortOrder': 'asc',
    'etfSort': 'by_name',
    'etfSortOrder': 'asc',
}


class InvestApi:
    def __init__(self, caller: ApiCaller) -> None:
        self._caller = caller

    async def accounts(self) -> list[JsonObject]:
        return as_list(await self._caller.get_json(ep.INVESTBOX_ACCOUNTS), 'accounts')

    async def portfolio(
        self,
        broker_account_id: str,
        date_from: date,
        date_to: date,
        *,
        currency: str = 'RUB',
        resolution: str = 'MONTH',
    ) -> JsonObject:
        query = {
            'brokerAccountId': broker_account_id,
            'from': date_from.isoformat(),
            'to': date_to.isoformat(),
            'currency': currency,
            'resolution': resolution,
            'include_cash_in_periods': 'true',
        }
        result: JsonObject = await self._caller.get_json(ep.PORTFOLIO_STATISTICS, query=query)
        return result

    async def operations(
        self, broker_account_id: str, *, operation_type: str = '', limit: int = 50
    ) -> tuple[list[JsonObject], bool]:
        query = {
            'brokerAccountId': broker_account_id,
            'limit': str(limit if limit > 0 else _ALL_OPERATIONS_LIMIT),
        }
        if operation_type:
            query['operationType'] = operation_type
        data = await self._caller.get_json(ep.INVEST_OPERATIONS, query=query)
        has_next = bool(data.get('hasNext')) if isinstance(data, dict) else False
        return as_list(data, 'items'), has_next

    async def securities(self, broker_account_id: str | None = None) -> list[JsonObject]:
        data = await self._caller.get_json(ep.PURCHASED_SECURITIES, query=_SECURITIES_SORT)
        portfolios = as_list(data, 'portfolios')
        if broker_account_id is None:
            return portfolios
        return [
            p
            for p in portfolios
            if str((p.get('brokerAccount') or {}).get('brokerAccountId')) == broker_account_id
        ]

    async def investbox_offers(self) -> Any:
        return await self._caller.get_json(ep.INVESTBOX_OFFERS)

    async def investbox_yield(self) -> Any:
        return await self._caller.get_json(ep.INVESTBOX_YIELD)

    async def broker_margin(self) -> Any:
        return await self._caller.get_json(ep.BROKER_MARGIN)

    async def pension_profile(self) -> Any:
        return await self._caller.get_json(ep.PENSION_PROFILE)
