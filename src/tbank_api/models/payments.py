from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any

from pydantic import AfterValidator, Field

from tbank_api.models.common import BankModel, Money, ResultModel
from tbank_api.protocol.formats import normalize_amount, normalize_phone

type Amount = Annotated[Decimal, AfterValidator(normalize_amount)]
type Phone = Annotated[str, AfterValidator(normalize_phone)]


class Recipient(ResultModel):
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
    id: str
    name: str = ''
    fields: tuple[dict[str, Any], ...] = ()


class SourceAccount(ResultModel):
    id: str
    name: str
    balance: Decimal
    is_credit: bool


class Commission(BankModel):
    value: Money | None = None
    total: Money | None = None
    min_amount: Decimal | None = None
    max_amount: Decimal | None = None
    description: str = ''
    unfinished_flag: bool = False


class PaymentQr(ResultModel):
    format: str
    fields: dict[str, str]
    requisites: dict[str, str]
    amount: Decimal | None
    hash: str


class Nds(StrEnum):
    INCLUDED = '323'
    EXEMPT = '322'


class SbpTransfer(ResultModel):
    phone: Phone
    amount: Amount
    message: str = ''
    recipient: Recipient | None = None
    source_account: str | None = None


class LegalTransfer(ResultModel):
    amount: Amount
    requisites: dict[str, str]
    from_qr: bool = False
    source_account: str | None = None


class BillPayment(ResultModel):
    provider_id: str
    fields: dict[str, str]
    amount: Amount
    group: str = ''
    source_account: str | None = None


type PaymentOrder = SbpTransfer | LegalTransfer | BillPayment


class PreparedPayment(ResultModel):
    order: SbpTransfer | LegalTransfer | BillPayment
    source_account: str
    pay_parameters: dict[str, Any]
    commission: Commission
    recipient: Recipient | None = None
    provider: Provider | None = None


class PaymentCompleted(ResultModel):
    payment_id: str
    idempotency_key: str
    amount: Money | None = None
    commission: Money | None = None
    debited: Money | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class AwaitingConfirmation(ResultModel):
    idempotency_key: str
    ticket: str
    initial_operation: str
    confirmation_type: str
    code_length: int
    payment_id: str


type PaymentResult = PaymentCompleted | AwaitingConfirmation
