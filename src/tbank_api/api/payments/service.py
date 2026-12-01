import time
from collections.abc import Callable
from decimal import Decimal
from typing import Any, Final

import httpx

from tbank_api.api.accounts import AccountsApi
from tbank_api.api.caller import ApiCaller
from tbank_api.api.payments.providers import ProvidersApi, validate_fields
from tbank_api.api.payments.recipients import RecipientsApi, pick_recipient
from tbank_api.errors import (
    InvalidAmount,
    PaymentOutcomeUnknown,
    ProviderFieldsInvalid,
    TransportError,
    ValidationError,
)
from tbank_api.models.common import Money
from tbank_api.models.payments import (
    AwaitingConfirmation,
    BillPayment,
    Commission,
    LegalTransfer,
    Nds,
    PaymentCompleted,
    PaymentOrder,
    PaymentQr,
    PaymentResult,
    PreparedPayment,
    Provider,
    Recipient,
    SbpTransfer,
)
from tbank_api.protocol import endpoints as ep
from tbank_api.protocol.constants import SBP_PHONE_POINTER_TYPE
from tbank_api.protocol.device import DeviceProfile
from tbank_api.protocol.envelope import ConfirmationPending, unwrap
from tbank_api.protocol.formats import wire_amount
from tbank_api.protocol.pay import build_confirm_request, build_pay_request
from tbank_api.protocol.qr import parse_payment_qr
from tbank_api.protocol.request import Credentials, HttpRequest

SBP_PROVIDER: Final = 'p2p-anybank'
LEGAL_PROVIDER: Final = 'transfer-legal'
LEGAL_GROUP: Final = 'Переводы'
_TRANSFER_FLAGS: Final = {'isTransferStatus': 'false', 'isUrgentTransfer': 'false'}
_DEVICE_FLAGS: Final = {'cellularService': 'WiFi', 'frontCamera': 'true'}


class PaymentsApi:
    """Transfers and bill payments. Available as `TBankClient.payments`.

    A payment takes three steps: `prepare` validates the order and quotes the commission
    without moving money, `execute` sends it, and `confirm` completes it when the bank
    asks for a one-time code.

    Attributes:
        recipients: Lookup of transfer recipients by phone.
        providers: Catalogue of payment providers.
    """

    def __init__(self, caller: ApiCaller, accounts: AccountsApi, device: DeviceProfile) -> None:
        self._caller = caller
        self._accounts = accounts
        self._device = device
        self.recipients = RecipientsApi(caller)
        self.providers = ProvidersApi(caller)
        self._last_key = 0

    def new_idempotency_key(self) -> str:
        """Generate a key for `execute`, distinct from every key this client issued before.

        Create one key per intended payment and keep it until the outcome is known:
        the bank treats requests with the same key as the same payment.
        """
        self._last_key = max(self._last_key + 1, time.time_ns() // 1_000_000)
        return str(self._last_key)

    async def resolve_recipient(self, phone: str) -> list[Recipient]:
        """List where money can be sent by phone. Shortcut for `recipients.resolve`.

        Args:
            phone: Recipient phone, any Russian mobile format.
        """
        return await self.recipients.resolve(phone)

    @staticmethod
    def parse_qr(qr: str) -> PaymentQr:
        """Parse a GOST R 56042-2014 payment QR offline.

        Args:
            qr: Text decoded from the QR image.

        Raises:
            InvalidPaymentQr: The text is not a payment QR.
        """
        return parse_payment_qr(qr)

    async def prepare(self, order: PaymentOrder) -> PreparedPayment:
        """Validate an order and quote its commission. Moves no money.

        Charges `order.source_account`, or `AccountsApi.default_source` when it is unset.

        Args:
            order: `SbpTransfer`, `LegalTransfer` or `BillPayment`.

        Raises:
            RecipientNotFound: The phone is neither a T-Bank client nor registered in SBP.
            AmbiguousRecipient: The phone maps to several banks and none is the default;
                pick one from `candidates` and set it as `SbpTransfer.recipient`.
            ProviderNotFound: The provider is not in the catalogue.
            ProviderFieldsInvalid: Fields do not match the provider's schema.
            InvalidAmount: The amount is outside the payment's limits.
            ValidationError: The order is inconsistent.
            NoSourceAccount: No source account is given and none can be chosen.
            UnexpectedResponse: An account or recipient lookup came back in an unknown shape.
        """
        source = order.source_account or await self._accounts.default_source()
        match order:
            case SbpTransfer():
                return await self._prepare_sbp(order, source)
            case LegalTransfer():
                return await self._prepare_legal(order, source)
            case BillPayment():
                return await self._prepare_bill(order, source)

    async def execute(self, prepared: PreparedPayment, idempotency_key: str) -> PaymentResult:
        """Send a prepared payment. Moves money.

        The request is never retried automatically. To retry, call again with the same
        `idempotency_key`, so the bank does not pay twice.

        Args:
            prepared: Result of `prepare`.
            idempotency_key: Key from `new_idempotency_key`, unique per intended payment.

        Returns:
            `PaymentCompleted`, or `AwaitingConfirmation` to pass to `confirm`.

        Raises:
            PaymentOutcomeUnknown: The request may or may not have been executed.
            ApiError: The bank rejected the payment.
        """
        parameters = {**prepared.pay_parameters, 'userPaymentId': idempotency_key}
        return await self._send(
            idempotency_key, lambda creds: build_pay_request(creds, self._device, parameters)
        )

    async def confirm(self, pending: AwaitingConfirmation, code: str) -> PaymentResult:
        """Complete a payment with the one-time code the bank sent.

        Args:
            pending: Result of `execute` that asked for confirmation.
            code: Code the bank sent, `pending.code_length` digits long.

        Returns:
            `PaymentCompleted`, or another `AwaitingConfirmation` for a further step.

        Raises:
            PaymentOutcomeUnknown: The request may or may not have been executed.
            ApiError: The bank rejected the code or the payment.
        """
        return await self._send(
            pending.idempotency_key,
            lambda creds: build_confirm_request(
                creds,
                self._device,
                ticket=pending.ticket,
                code=code,
                initial_operation=pending.initial_operation,
                confirmation_type=pending.confirmation_type,
            ),
        )

    async def commission(
        self,
        *,
        provider: str,
        payment_type: str,
        source_account: str,
        amount: Decimal,
        provider_fields: dict[str, str],
    ) -> Commission:
        """Quote the commission and limits of a payment without `prepare`.

        Args:
            provider: Provider id, e.g. `'p2p-anybank'` for SBP transfers.
            payment_type: `'Transfer'` for transfers, `'Payment'` for bill payments.
            source_account: Account to charge.
            amount: Amount in rubles.
            provider_fields: Provider-specific fields of the payment.

        Raises:
            InvalidAmount: The amount is outside the payment's limits.
        """
        parameters = {
            'account': source_account,
            'moneyAmount': wire_amount(amount),
            'currency': 'RUB',
            'paymentType': payment_type,
            'provider': provider,
            'providerFields': provider_fields,
            **_TRANSFER_FLAGS,
        }
        body = {'payParameters': parameters}
        data = await self._caller.get_json(ep.PAYMENT_COMMISSION, body=body)
        commission = Commission.model_validate(data if isinstance(data, dict) else {})
        _check_limits(commission, amount)
        return commission

    async def _prepare_sbp(self, order: SbpTransfer, source: str) -> PreparedPayment:
        recipient = order.recipient
        if recipient is None:
            recipient = pick_recipient(order.phone, await self.recipients.resolve(order.phone))
        elif recipient.phone != order.phone:
            raise ValidationError('the chosen recipient was resolved for a different phone')
        fields = {
            'pointerType': SBP_PHONE_POINTER_TYPE,
            'pointer': order.phone,
            'maskedFIO': recipient.masked_name,
            'pointerLinkId': recipient.pointer_link_id,
        }
        if recipient.bank_member_id:
            fields['bankMemberId'] = recipient.bank_member_id
        commission = await self.commission(
            provider=SBP_PROVIDER,
            payment_type='Transfer',
            source_account=source,
            amount=order.amount,
            provider_fields=fields,
        )
        if order.message:
            fields['message'] = order.message
        return PreparedPayment(
            order=order,
            source_account=source,
            pay_parameters=_pay_parameters(SBP_PROVIDER, source, order.amount, fields, True),
            commission=commission,
            recipient=recipient,
        )

    async def _prepare_legal(self, order: LegalTransfer, source: str) -> PreparedPayment:
        fields = {k: v.strip() for k, v in order.requisites.items() if v.strip()}
        fields.setdefault('nds', Nds.EXEMPT.value)
        provider = await self._validated(LEGAL_PROVIDER, LEGAL_GROUP, fields)
        commission = await self.commission(
            provider=LEGAL_PROVIDER,
            payment_type='Transfer',
            source_account=source,
            amount=order.amount,
            provider_fields=fields,
        )
        parameters = _pay_parameters(LEGAL_PROVIDER, source, order.amount, fields, True)
        if order.from_qr:
            parameters['paidByPhoto'] = 'QR'
        return PreparedPayment(
            order=order,
            source_account=source,
            pay_parameters=parameters,
            commission=commission,
            provider=provider,
        )

    async def _prepare_bill(self, order: BillPayment, source: str) -> PreparedPayment:
        fields = dict(order.fields)
        provider = await self._validated(order.provider_id, order.group, fields)
        commission = await self.commission(
            provider=order.provider_id,
            payment_type='Payment',
            source_account=source,
            amount=order.amount,
            provider_fields=fields,
        )
        return PreparedPayment(
            order=order,
            source_account=source,
            pay_parameters=_pay_parameters(order.provider_id, source, order.amount, fields),
            commission=commission,
            provider=provider,
        )

    async def _validated(self, provider_id: str, group: str, fields: dict[str, str]) -> Provider:
        provider = await self.providers.find(provider_id, group=group)
        if problems := validate_fields(provider, fields):
            raise ProviderFieldsInvalid(provider_id, problems)
        return provider

    async def _send(
        self, idempotency_key: str, build: Callable[[Credentials], HttpRequest]
    ) -> PaymentResult:
        try:
            response = await self._caller.send_once(build)
        except TransportError as exc:
            raise PaymentOutcomeUnknown(idempotency_key, exc) from exc
        return _result(response, idempotency_key)


def _pay_parameters(
    provider: str,
    source: str,
    amount: Decimal,
    fields: dict[str, str],
    transfer: bool = False,
) -> dict[str, Any]:
    return {
        'provider': provider,
        'currency': 'RUB',
        'account': source,
        'moneyAmount': wire_amount(amount),
        'providerFields': fields,
        **(_TRANSFER_FLAGS if transfer else {}),
        **_DEVICE_FLAGS,
    }


def _check_limits(commission: Commission, amount: Decimal) -> None:
    if commission.min_amount is not None and amount < commission.min_amount:
        raise InvalidAmount(f'minimum amount for this payment is {commission.min_amount}')
    if commission.max_amount is not None and amount > commission.max_amount:
        raise InvalidAmount(f'maximum amount for this payment is {commission.max_amount}')


def _result(response: httpx.Response, idempotency_key: str) -> PaymentResult:
    if response.status_code >= 500:
        raise PaymentOutcomeUnknown(
            idempotency_key, TransportError(f'HTTP {response.status_code}')
        )
    try:
        payload = unwrap(response.status_code, response.content)
    except ConfirmationPending as exc:
        pending = exc.pending
        return AwaitingConfirmation(
            idempotency_key=idempotency_key,
            ticket=pending.ticket,
            initial_operation=pending.initial_operation,
            confirmation_type=pending.confirmation_type,
            code_length=pending.code_length,
            payment_id=pending.payment_id,
        )
    except TransportError as exc:
        raise PaymentOutcomeUnknown(idempotency_key, exc) from exc
    payload = payload if isinstance(payload, dict) else {}
    info = payload.get('commissionInfo') or {}
    return PaymentCompleted(
        payment_id=str(payload.get('paymentId') or payload.get('id') or ''),
        idempotency_key=idempotency_key,
        amount=_money(info.get('amount')),
        commission=_money(info.get('commission')),
        debited=_money(info.get('amountWithCommission')),
        raw=payload,
    )


def _money(value: Any) -> Money | None:
    return Money.model_validate(value) if value is not None else None
