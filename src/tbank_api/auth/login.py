from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from tbank_api.auth.manager import SessionManager
from tbank_api.auth.oidc import Cookies
from tbank_api.auth.state import SessionState
from tbank_api.errors import LoginError
from tbank_api.protocol.envelope import excerpt
from tbank_api.protocol.formats import normalize_phone


class LoginStep(StrEnum):
    OTP = 'otp'
    PASSWORD = 'password'
    PIN = 'pin'


@dataclass(frozen=True, slots=True)
class LoginChallenge:
    step: str


class LoginFlow:
    def __init__(self, sessions: SessionManager) -> None:
        self._sessions = sessions
        self._id = sessions.id_api
        self._device = sessions.device()
        self._cid = ''
        self._token = ''
        self._cookies: Cookies = {}
        self._challenge: LoginChallenge | None = None

    async def start(self, phone: str) -> LoginChallenge | SessionState:
        self._cid, self._cookies = await self._id.authorize(self._device.device_id, {})
        return await self._step(
            {
                'step': 'phone',
                'phone': normalize_phone(phone),
                'fingerprint': self._device.fingerprint,
            }
        )

    async def submit(self, value: str) -> LoginChallenge | SessionState:
        if self._challenge is None:
            raise LoginError('NO_CHALLENGE', 'call start() first')
        kind = self._challenge.step
        form = {'step': kind, kind: value}
        if self._token:
            form['token'] = self._token
        return await self._step(form)

    async def _step(
        self, form: dict[str, str], *, completing: bool = False
    ) -> LoginChallenge | SessionState:
        data, self._cookies = await self._id.step(self._cid, form, self._cookies)
        if token := data.get('token'):
            self._token = str(token)
        if code := data.get('code'):
            return await self._finish(str(code))
        step = str(data.get('step') or '')
        if step == 'complete' and not completing:
            return await self._step({'step': 'complete'}, completing=True)
        if not step or step == 'complete':
            raise LoginError('UNEXPECTED_STEP', _describe(data))
        self._challenge = LoginChallenge(step)
        return self._challenge

    async def _finish(self, code: str) -> SessionState:
        grant, self._cookies = await self._id.exchange_code(
            code, self._device.device_id, self._cookies
        )
        self._challenge = None
        return await self._sessions.adopt(grant, self._cookies, self._device)


def _describe(data: dict[str, Any]) -> str:
    return excerpt(', '.join(sorted(data)))
