from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any

from pydantic import AfterValidator, Field

from tbank_api.models.common import BankModel, Money, ResultModel
from tbank_api.protocol.formats import normalize_amount, normalize_phone

type Amount = Annotated[Decimal, AfterValidator(normalize_amount)]
type Phone = Annotated[str, AfterValidator(normalize_phone)]


class Recipient(ResultModel):
    """An account a phone number can receive transfers to.

    Attributes:
        masked_name: Recipient name as the bank discloses it, e.g. `Иван И.`.
        bank_member_id: SBP id of the recipient's bank, if the bank reports one.
        is_default_bank: Whether the recipient chose this bank as default for SBP.
        is_tbank: Whether the transfer stays inside T-Bank.
    """

    phone: str
    masked_name: str
    bank_name: str
    bank_id: str
    bank_member_id: str | None
    pointer_link_id: str
    workflow_type: str
    is_default_bank: bool
    is_tbank: bool


class ProviderField(ResultModel):
    """A field a payment to a provider takes, from `pay_fields`.

    Attributes:
        id: Key to use in `BillPayment.fields`.
        regexp: Pattern the value must fully match; empty if any.
    """

    id: str
    name: str
    regexp: str = ''
    hint: str = ''
    type: str = ''
    required: bool = False
    editable: bool = True
    order: int = 0
    default_value: str = ''


class Provider(BankModel):
    """A payment provider, such as a utility or mobile operator.

    Attributes:
        fields: Raw field schema; see `pay_fields` for a typed view.
    """

    id: str
    name: str = ''
    fields: tuple[dict[str, Any], ...] = ()


class SourceAccount(ResultModel):
    """An account a payment can be charged to."""

    id: str
    name: str
    balance: Decimal
    is_credit: bool


class Commission(BankModel):
    """Commission and limits quoted for a payment.

    Attributes:
        value: Commission amount.
        total: Total charged, as quoted by the bank.
        min_amount: Smallest allowed amount.
        max_amount: Largest allowed amount.
    """

    value: Money | None = None
    total: Money | None = None
    min_amount: Decimal | None = None
    max_amount: Decimal | None = None
    description: str = ''
    unfinished_flag: bool = False


class PaymentQr(ResultModel):
    """A parsed GOST R 56042-2014 payment QR.

    Attributes:
        format: Header of the QR, e.g. `ST00012`.
        fields: All fields as written in the QR.
        requisites: Fields mapped to `LegalTransfer.requisites` keys.
        amount: Amount in rubles, if the QR has one.
        hash: SHA-1 of the QR text.
    """

    format: str
    fields: dict[str, str]
    requisites: dict[str, str]
    amount: Decimal | None
    hash: str


class Nds(StrEnum):
    """VAT options of a transfer by requisites."""

    INCLUDED = '323'
    EXEMPT = '322'


class SbpTransfer(ResultModel):
    """A transfer by phone number, inside T-Bank or via SBP.

    Attributes:
        phone: Recipient phone, any Russian mobile format.
        amount: Amount in rubles.
        message: Message to the recipient.
        recipient: Bank to send to, from `PaymentsApi.resolve_recipient`; chosen
            automatically when unset.
        source_account: Account to charge; `AccountsApi.default_source` when unset.
    """

    phone: Phone
    amount: Amount
    message: str = ''
    recipient: Recipient | None = None
    source_account: str | None = None


class LegalTransfer(ResultModel):
    """A transfer by bank requisites, e.g. to a company.

    Attributes:
        amount: Amount in rubles.
        requisites: Provider fields of `transfer-legal`, e.g. from `PaymentQr.requisites`.
        from_qr: Whether the requisites come from a scanned QR.
        source_account: Account to charge; `AccountsApi.default_source` when unset.
    """

    amount: Amount
    requisites: dict[str, str]
    from_qr: bool = False
    source_account: str | None = None


class BillPayment(ResultModel):
    """A payment to a provider from the catalogue.

    Attributes:
        provider_id: Provider id from `ProvidersApi`.
        fields: Provider fields, keyed by `ProviderField.id`.
        amount: Amount in rubles.
        group: Catalogue group to search the provider in.
        source_account: Account to charge; `AccountsApi.default_source` when unset.
    """

    provider_id: str
    fields: dict[str, str]
    amount: Amount
    group: str = ''
    source_account: str | None = None


type PaymentOrder = SbpTransfer | LegalTransfer | BillPayment


class PreparedPayment(ResultModel):
    """A validated payment ready for `PaymentsApi.execute`.

    Attributes:
        commission: Quoted commission and limits; show it before executing.
        recipient: Chosen recipient, for transfers by phone.
        provider: Provider with its schema, for other payments.
    """

    order: SbpTransfer | LegalTransfer | BillPayment
    source_account: str
    pay_parameters: dict[str, Any]
    commission: Commission
    recipient: Recipient | None = None
    provider: Provider | None = None


class PaymentCompleted(ResultModel):
    """A payment the bank accepted.

    Attributes:
        payment_id: Id for `DocumentsApi.receipt_pdf`.
        debited: Amount plus commission charged to the account.
        raw: Full bank response.
    """

    payment_id: str
    idempotency_key: str
    amount: Money | None = None
    commission: Money | None = None
    debited: Money | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class AwaitingConfirmation(ResultModel):
    """A payment waiting for a one-time code; pass it to `PaymentsApi.confirm`.

    Attributes:
        confirmation_type: How the code is delivered, e.g. `SMSBYID`.
        code_length: Expected number of digits; 0 if unknown.
    """

    idempotency_key: str
    ticket: str
    initial_operation: str
    confirmation_type: str
    code_length: int
    payment_id: str


type PaymentResult = PaymentCompleted | AwaitingConfirmation
