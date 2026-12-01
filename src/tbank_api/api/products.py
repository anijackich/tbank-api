from typing import Any

from tbank_api.api.caller import ApiCaller
from tbank_api.api.payload import as_list
from tbank_api.models.common import JsonObject
from tbank_api.protocol import endpoints as ep
from tbank_api.protocol.endpoints import Endpoint
from tbank_api.protocol.formats import normalize_phone


class ProductsApi:
    def __init__(self, caller: ApiCaller) -> None:
        self._caller = caller

    async def _get(self, endpoint: Endpoint, **query: str) -> Any:
        return await self._caller.get_json(endpoint, query=query or None)

    async def profile(self) -> JsonObject:
        result: JsonObject = await self._get(ep.USER_INFO)
        return result

    async def loans(self) -> Any:
        return await self._get(ep.ACTIVE_LOANS)

    async def credit_payment_schedule(self) -> Any:
        return await self._get(ep.CREDIT_PAYMENT_SCHEDULE)

    async def credit_rating(self) -> Any:
        return await self._get(ep.CREDIT_RATING)

    async def subscriptions(self) -> Any:
        return await self._get(ep.SUBSCRIPTIONS)

    async def subscription_bills(self) -> Any:
        return await self._get(ep.SUBSCRIPTION_BILLS)

    async def merchant_subscriptions(self) -> Any:
        return await self._get(ep.MERCHANT_SUBSCRIPTIONS)

    async def invoices(self) -> Any:
        return await self._get(ep.INVOICES_TO_PAY)

    async def templates(self) -> Any:
        return await self._get(ep.PAYMENT_TEMPLATES)

    async def autopayments(self) -> Any:
        return await self._get(ep.AUTOPAYMENTS)

    async def shortcuts(self) -> Any:
        return await self._get(ep.PAYMENT_SHORTCUTS)

    async def sbp_subscriptions(self) -> Any:
        return await self._get(ep.SBP_SUBSCRIPTIONS)

    async def sbp_own_accounts(self, phone: str) -> Any:
        return await self._get(ep.SBP_ME2ME, pointer=normalize_phone(phone))

    async def contacts(self) -> Any:
        return await self._get(ep.CONTACTS)

    async def offers(self) -> Any:
        return await self._get(ep.CLIENT_OFFERS)

    async def services(self) -> Any:
        return await self._get(ep.SERVICES)

    async def bundles(self) -> Any:
        return await self._get(ep.BUNDLES)

    async def manager(self) -> Any:
        return await self._get(ep.MANAGER_INFO)

    async def shared_resources(self, *, owned: bool = False) -> Any:
        return await self._get(ep.SHARED_RESOURCES_OWNED if owned else ep.SHARED_RESOURCES)

    async def business_account(self) -> Any:
        return await self._get(ep.BUSINESS_ACCOUNT_INFO)

    async def gifts(self) -> Any:
        return await self._get(ep.GIFTS)

    async def appointments(self) -> Any:
        return await self._get(ep.APPOINTMENTS)

    async def finhealth_presets(self) -> Any:
        return await self._get(ep.FINHEALTH_PRESETS)

    async def finhealth_balance_total(self) -> Any:
        return await self._get(ep.FINHEALTH_BALANCE_TOTAL)

    async def finhealth_balance_turnover(self) -> Any:
        return await self._get(ep.FINHEALTH_BALANCE_TURNOVER)

    async def finhealth_invest_turnover(self) -> Any:
        return await self._get(ep.FINHEALTH_INVEST_TURNOVER)


class DocumentsApi:
    def __init__(self, caller: ApiCaller) -> None:
        self._caller = caller

    async def bank_documents(self) -> list[JsonObject]:
        return as_list(await self._caller.get_json(ep.BANK_DOCUMENTS))

    async def receipt_pdf(self, payment_id: str) -> bytes:
        query = {'paymentId': payment_id}
        return await self._caller.get_bytes(ep.PAYMENT_RECEIPT_PDF, query=query)
