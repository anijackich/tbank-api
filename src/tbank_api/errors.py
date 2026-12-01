from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tbank_api.models.payments import Recipient


class TBankError(Exception):
    """Base class of all errors raised by the library."""


class TransportError(TBankError):
    """The request failed before a bank response could be read: network, TLS or timeout."""


class UnreadableResponse(TransportError):
    """The bank answered with success but the body is not valid JSON."""

    def __init__(self, status: int, excerpt: str) -> None:
        super().__init__(f'HTTP {status}: unreadable body: {excerpt}')
        self.status = status


class UnexpectedResponse(TBankError):
    """The bank answered with success, but not in the shape this library expects.

    Usually means the bank changed its protocol; `path` and `shape` belong in a bug report.

    Attributes:
        path: Endpoint path.
        shape: Top-level keys of the payload, or its type; never values.
    """

    def __init__(self, path: str, shape: str) -> None:
        super().__init__(f'{path}: unexpected response shape: {shape}')
        self.path = path
        self.shape = shape


class ApiError(TBankError):
    """The bank rejected a request.

    Attributes:
        code: Bank error code, or `HTTP_<status>`.
        message: Bank error message, if any.
        status: HTTP status, if known.
    """

    def __init__(self, code: str, message: str = '', *, status: int | None = None) -> None:
        super().__init__(f'{code}: {message}' if message else code)
        self.code = code
        self.message = message
        self.status = status


class SessionExpired(ApiError):
    """The session could not be renewed automatically; log in again."""


class NotAuthenticated(TBankError):
    """A request needs a session but none is loaded; log in first."""


class LoginError(ApiError):
    """The bank rejected a login step."""


class PaymentOutcomeUnknown(TBankError):
    """A payment request failed in a way that does not tell whether it was executed.

    Check the operation history before retrying, and retry only with the same key.

    Attributes:
        idempotency_key: Key of the payment in question.
    """

    def __init__(self, idempotency_key: str, cause: Exception) -> None:
        super().__init__(f'payment {idempotency_key}: outcome unknown ({cause})')
        self.idempotency_key = idempotency_key


class ValidationError(TBankError, ValueError):
    """Input was rejected before contacting the bank."""


class InvalidAmount(ValidationError):
    """The amount is not a positive number or is outside the payment's limits."""


class InvalidPhone(ValidationError):
    """The phone is not a Russian mobile number."""


class InvalidPaymentQr(ValidationError):
    """The text is not a GOST R 56042-2014 payment QR."""


class ProviderFieldsInvalid(ValidationError):
    """Payment fields do not match the provider's schema.

    Attributes:
        provider_id: Provider the fields were checked against.
        problems: Human-readable problems, one per field.
    """

    def __init__(self, provider_id: str, problems: Sequence[str]) -> None:
        super().__init__(f'{provider_id}: ' + '; '.join(problems))
        self.provider_id = provider_id
        self.problems = tuple(problems)


class NoSourceAccount(ValidationError):
    """No account can be charged implicitly; set `source_account` on the order."""


class ProviderNotFound(ValidationError):
    """The provider is not in the catalogue."""


class RecipientNotFound(TBankError):
    """The phone is neither a T-Bank client nor registered in SBP."""


class AmbiguousRecipient(TBankError):
    """The phone maps to several banks and none is the default.

    Pick one of `candidates` and set it as `SbpTransfer.recipient`.

    Attributes:
        phone: Phone that was resolved.
        candidates: Banks the phone can receive transfers to.
    """

    def __init__(self, phone: str, candidates: Sequence[Recipient]) -> None:
        super().__init__(f'{phone} maps to {len(candidates)} accounts; choose one explicitly')
        self.phone = phone
        self.candidates = tuple(candidates)
