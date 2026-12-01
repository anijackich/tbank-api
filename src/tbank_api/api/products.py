from typing import Any

from tbank_api.api.caller import ApiCaller
from tbank_api.api.payload import as_list
from tbank_api.models.common import JsonObject
from tbank_api.protocol import endpoints as ep
from tbank_api.protocol.endpoints import Endpoint
from tbank_api.protocol.formats import normalize_phone


class ProductsApi:
    """Other bank products and profile data, returned as raw JSON.

    Available as `TBankClient.products`.
    """

    def __init__(self, caller: ApiCaller) -> None:
        self._caller = caller

    async def _get(self, endpoint: Endpoint, **query: str) -> Any:
        return await self._caller.get_json(endpoint, query=query or None)

    async def profile(self) -> JsonObject:
        """Fetch the user profile (OIDC userinfo)."""
        result: JsonObject = await self._get(ep.USER_INFO)
        return result

    async def loans(self) -> Any:
        """List active loans."""
        return await self._get(ep.ACTIVE_LOANS)

    async def credit_payment_schedule(self) -> Any:
        """Fetch the repayment schedule of credit products."""
        return await self._get(ep.CREDIT_PAYMENT_SCHEDULE)

    async def credit_rating(self) -> Any:
        """Fetch the credit rating as shown in the app."""
        return await self._get(ep.CREDIT_RATING)

    async def subscriptions(self) -> Any:
        """List subscriptions managed by the bank."""
        return await self._get(ep.SUBSCRIPTIONS)

    async def subscription_bills(self) -> Any:
        """List upcoming charges for bank subscriptions."""
        return await self._get(ep.SUBSCRIPTION_BILLS)

    async def merchant_subscriptions(self) -> Any:
        """List recurring card charges by merchants."""
        return await self._get(ep.MERCHANT_SUBSCRIPTIONS)

    async def invoices(self) -> Any:
        """List bills issued to the user and awaiting payment."""
        return await self._get(ep.INVOICES_TO_PAY)

    async def templates(self) -> Any:
        """List saved payment templates."""
        return await self._get(ep.PAYMENT_TEMPLATES)

    async def autopayments(self) -> Any:
        """List configured automatic payments."""
        return await self._get(ep.AUTOPAYMENTS)

    async def shortcuts(self) -> Any:
        """List payment shortcuts from the app home screen."""
        return await self._get(ep.PAYMENT_SHORTCUTS)

    async def sbp_subscriptions(self) -> Any:
        """List SBP subscriptions linked to the user's accounts."""
        return await self._get(ep.SBP_SUBSCRIPTIONS)

    async def sbp_own_accounts(self, phone: str) -> Any:
        """Fetch the SBP me2me lookup for `phone`: the user's accounts in other banks.

        Args:
            phone: The user's phone, any Russian mobile format.

        Raises:
            InvalidPhone: `phone` is not a Russian mobile number.
        """
        return await self._get(ep.SBP_ME2ME, pointer=normalize_phone(phone))

    async def contacts(self) -> Any:
        """List the user's contacts known to the bank."""
        return await self._get(ep.CONTACTS)

    async def offers(self) -> Any:
        """List personal product offers."""
        return await self._get(ep.CLIENT_OFFERS)

    async def services(self) -> Any:
        """List connected bank services."""
        return await self._get(ep.SERVICES)

    async def bundles(self) -> Any:
        """List product bundles."""
        return await self._get(ep.BUNDLES)

    async def manager(self) -> Any:
        """Fetch the personal manager's contacts, if one is assigned."""
        return await self._get(ep.MANAGER_INFO)

    async def shared_resources(self, *, owned: bool = False) -> Any:
        """List shared accounts and cards.

        Args:
            owned: List resources the user shares with others instead of ones shared with
                the user.
        """
        return await self._get(ep.SHARED_RESOURCES_OWNED if owned else ep.SHARED_RESOURCES)

    async def business_account(self) -> Any:
        """Fetch the linked business account, if any."""
        return await self._get(ep.BUSINESS_ACCOUNT_INFO)

    async def gifts(self) -> Any:
        """List gifts addressed to the user."""
        return await self._get(ep.GIFTS)

    async def appointments(self) -> Any:
        """List active deliveries and meetings with bank representatives."""
        return await self._get(ep.APPOINTMENTS)

    async def finhealth_presets(self) -> Any:
        """Fetch the financial health dashboard presets."""
        return await self._get(ep.FINHEALTH_PRESETS)

    async def finhealth_balance_total(self) -> Any:
        """Fetch total balances across all products."""
        return await self._get(ep.FINHEALTH_BALANCE_TOTAL)

    async def finhealth_balance_turnover(self) -> Any:
        """Fetch income and spending turnover of the balance."""
        return await self._get(ep.FINHEALTH_BALANCE_TURNOVER)

    async def finhealth_invest_turnover(self) -> Any:
        """Fetch the turnover of investments."""
        return await self._get(ep.FINHEALTH_INVEST_TURNOVER)


class DocumentsApi:
    """Bank documents and payment receipts. Available as `TBankClient.documents`."""

    def __init__(self, caller: ApiCaller) -> None:
        self._caller = caller

    async def bank_documents(self) -> list[JsonObject]:
        """List bank documents and certificates available to the user."""
        return as_list(await self._caller.get_json(ep.BANK_DOCUMENTS))

    async def receipt_pdf(self, payment_id: str) -> bytes:
        """Download the PDF receipt of a completed payment.

        Args:
            payment_id: See `PaymentCompleted.payment_id`.
        """
        query = {'paymentId': payment_id}
        return await self._caller.get_bytes(ep.PAYMENT_RECEIPT_PDF, query=query)
