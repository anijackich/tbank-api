import json
from dataclasses import dataclass
from typing import Any, Final

from tbank_api.errors import ApiError, SessionExpired, UnreadableResponse

_OK_CODES: Final = frozenset({'ok', '0', 'success', ''})
SESSION_EXPIRED_CODES: Final = frozenset(
    {
        'NOT_AUTHORIZED',
        'SESSION_EXPIRED',
        'SESSION_NOT_FOUND',
        'NO_SESSION',
        'UNAUTHORIZED',
        'DEVICE_LINK_REMOVED',
        'REAUTH',
        'INVALID_SESSION',
        'invalid_grant',
        'invalid_token',
    }
)
CONFIRMATION_CODES: Final = frozenset(
    {
        'WAITING_CONFIRMATION',
        'CONFIRMATION_NEEDED',
        'CONFIRMATION_REQUIRED',
        'NEED_CONFIRMATION',
        'NEED_CONFIRM',
    }
)
_AUTH_STATUSES: Final = frozenset({401, 403})
_MESSAGE_KEYS: Final = ('errorMessage', 'message', 'error_description', 'plainMessage', 'detail')


@dataclass(frozen=True, slots=True)
class PendingConfirmation:
    ticket: str
    initial_operation: str
    confirmation_type: str
    code_length: int
    payment_id: str


class ConfirmationPending(ApiError):
    def __init__(self, code: str, message: str, pending: PendingConfirmation) -> None:
        super().__init__(code, message)
        self.pending = pending


def excerpt(text: str, limit: int = 200) -> str:
    return text if len(text) <= limit else f'{text[:limit]}… (+{len(text) - limit} chars)'


def payload_shape(data: Any) -> str:
    if isinstance(data, dict):
        return excerpt(', '.join(sorted(map(str, data))))
    return type(data).__name__


def unwrap(status: int, body: bytes) -> Any:
    ok = 200 <= status < 300
    try:
        data = json.loads(body) if body else None
    except ValueError:
        if ok:
            raise UnreadableResponse(status, excerpt(body.decode(errors='replace'))) from None
        raise _status_error(status, body.decode(errors='replace'), None) from None

    if isinstance(data, dict):
        code = str(data.get('resultCode') or data.get('ResultCode') or data.get('error') or '')
        if code.lower() not in _OK_CODES:
            message = str(
                data.get('errorMessage')
                or data.get('error_description')
                or data.get('plainMessage')
                or ''
            )
            if code.upper() in CONFIRMATION_CODES:
                raise ConfirmationPending(code, message, _pending_confirmation(data))
            if is_session_error(code):
                raise SessionExpired(code, message, status=status)
            raise ApiError(code, message, status=status)
        if not ok:
            raise _status_error(status, '', data)
        if 'payload' in data:
            return data['payload']
        if 'result' in data:
            return data['result']
        return data
    if not ok:
        raise _status_error(status, '', data)
    return data


def is_session_error(code: str) -> bool:
    lowered = code.lower()
    return code in SESSION_EXPIRED_CODES or 'session' in lowered or 'authoriz' in lowered


def _status_error(status: int, raw: str, data: Any) -> ApiError:
    message = ''
    if isinstance(data, dict):
        message = next((str(data[key]) for key in _MESSAGE_KEYS if data.get(key)), '')
        if error_code := data.get('errorCode'):
            message = f'{error_code}: {message}' if message else str(error_code)
    message = excerpt(message or raw)
    error = SessionExpired if status in _AUTH_STATUSES else ApiError
    return error(f'HTTP_{status}', message, status=status)


def _pending_confirmation(data: dict[str, Any]) -> PendingConfirmation:
    types = [str(t) for t in data.get('confirmations') or []]
    confirmation_type = types[0] if types else str(data.get('confirmationType') or '')
    details = (data.get('confirmationData') or {}).get(confirmation_type) or {}
    return PendingConfirmation(
        ticket=str(data.get('operationTicket') or ''),
        initial_operation=str(data.get('initialOperation') or 'pay'),
        confirmation_type=confirmation_type or 'SMSBYID',
        code_length=int(details.get('codeLength') or 0),
        payment_id=str(details.get('paymentId') or ''),
    )
