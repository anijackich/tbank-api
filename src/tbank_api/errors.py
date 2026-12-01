from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tbank_api.models.payments import Recipient


class TBankError(Exception):
    pass


class TransportError(TBankError):
    pass


class UnreadableResponse(TransportError):
    def __init__(self, status: int, excerpt: str) -> None:
        super().__init__(f'HTTP {status}: unreadable body: {excerpt}')
        self.status = status


class ApiError(TBankError):
    def __init__(self, code: str, message: str = '', *, status: int | None = None) -> None:
        super().__init__(f'{code}: {message}' if message else code)
        self.code = code
        self.message = message
        self.status = status


class SessionExpired(ApiError):
    pass


class NotAuthenticated(TBankError):
    pass


class LoginError(ApiError):
    pass


class PaymentOutcomeUnknown(TBankError):
    def __init__(self, idempotency_key: str, cause: Exception) -> None:
        super().__init__(f'payment {idempotency_key}: outcome unknown ({cause})')
        self.idempotency_key = idempotency_key


class ValidationError(TBankError, ValueError):
    pass


class InvalidAmount(ValidationError):
    pass


class InvalidPhone(ValidationError):
    pass


class InvalidPaymentQr(ValidationError):
    pass


class ProviderFieldsInvalid(ValidationError):
    def __init__(self, provider_id: str, problems: Sequence[str]) -> None:
        super().__init__(f'{provider_id}: ' + '; '.join(problems))
        self.provider_id = provider_id
        self.problems = tuple(problems)


class ProviderNotFound(ValidationError):
    pass


class RecipientNotFound(TBankError):
    pass


class AmbiguousRecipient(TBankError):
    def __init__(self, phone: str, candidates: Sequence[Recipient]) -> None:
        super().__init__(f'{phone} maps to {len(candidates)} accounts; choose one explicitly')
        self.phone = phone
        self.candidates = tuple(candidates)
