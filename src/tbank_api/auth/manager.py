import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any, Final

from tbank_api.auth.oidc import IdApi
from tbank_api.auth.state import SessionState, TokenGrant
from tbank_api.auth.store import SessionStore
from tbank_api.errors import ApiError, LoginError, NotAuthenticated, SessionExpired, TBankError
from tbank_api.protocol.endpoints import PING
from tbank_api.protocol.envelope import unwrap
from tbank_api.protocol.request import Credentials, build_request
from tbank_api.transport.http import HttpTransport

logger = logging.getLogger('tbank_api')

_CLIENT_LEVEL: Final = 'CLIENT'
_LEVEL_MARGIN_S: Final = 30
_PROPAGATION_TIMEOUT_S: Final = 8.0
_PROPAGATION_INTERVAL_S: Final = 0.3


class SessionManager:
    def __init__(
        self,
        transport: HttpTransport,
        store: SessionStore,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._transport = transport
        self._store = store
        self._clock = clock
        self._id = IdApi(transport)
        self._lock = asyncio.Lock()
        self._state: SessionState | None = None
        self._client_level_until = 0.0

    @property
    def id_api(self) -> IdApi:
        return self._id

    @property
    def state(self) -> SessionState | None:
        return self._state

    @property
    def authenticated(self) -> bool:
        return self._state is not None and self._state.authenticated

    def device(self) -> SessionState:
        return self._state or SessionState.new_device()

    async def load(self) -> None:
        self._state = await self._store.load()

    async def ensure_fresh(self) -> Credentials:
        state = self._require()
        if state.needs_mint(self._clock()):
            async with self._lock:
                state = self._require()
                if state.needs_mint(self._clock()):
                    await self._remint(state)
        return self._require().credentials()

    async def ensure_client_level(self) -> Credentials:
        credentials = await self.ensure_fresh()
        if self._level_confirmed():
            return credentials
        return await self.raise_level(trust_cached=True)

    async def raise_level(self, *, trust_cached: bool = False) -> Credentials:
        async with self._lock:
            if trust_cached and self._level_confirmed():
                return self._require().credentials()
            if await self._access_level() != _CLIENT_LEVEL:
                await self._remint(self._require())
                await self._access_level()
        return self._require().credentials()

    async def adopt(
        self, grant: TokenGrant, sso_cookies: dict[str, str], device: SessionState
    ) -> SessionState:
        async with self._lock:
            await self._install(device.with_grant(grant, self._clock(), sso_cookies))
        return self._require()

    async def _remint(self, state: SessionState) -> None:
        try:
            grant = await self._id.refresh(state)
        except ApiError as exc:
            if not state.can_relogin:
                raise SessionExpired(exc.code, exc.message, status=exc.status) from exc
            logger.info('refresh grant rejected (%s); trying silent re-login', exc.code)
            await self._silent_relogin(state)
        else:
            await self._install(state.with_grant(grant, self._clock()))

    async def _silent_relogin(self, state: SessionState) -> None:
        cookies = state.plain_sso_cookies()
        try:
            cid, cookies = await self._id.authorize(state.device_id, cookies)
            data, cookies = await self._id.step(
                cid, {'step': 'fingerprint', 'fingerprint': state.fingerprint}, cookies
            )
            if not (code := data.get('code')):
                raise LoginError('NO_CODE', 'silent re-login did not yield an authorization code')
            grant, cookies = await self._id.exchange_code(str(code), state.device_id, cookies)
        except LoginError as exc:
            raise SessionExpired(exc.code, exc.message, status=exc.status) from exc
        await self._install(state.with_grant(grant, self._clock(), cookies))

    async def _install(self, state: SessionState) -> None:
        self._state = state
        self._client_level_until = 0.0
        await self._wait_for_propagation()
        try:
            await self._store.save(state)
        except Exception:
            logger.exception('failed to persist the rotated session; the next process must log in')

    async def _wait_for_propagation(self) -> None:
        deadline = time.monotonic() + _PROPAGATION_TIMEOUT_S
        while True:
            try:
                await self._access_level()
                return
            except TBankError:
                if time.monotonic() >= deadline:
                    return
                await asyncio.sleep(_PROPAGATION_INTERVAL_S)

    async def _access_level(self) -> str | None:
        response = await self._transport.send(build_request(PING, self._require().credentials()))
        payload: Any = unwrap(response.status_code, response.content)
        level = payload.get('accessLevel') if isinstance(payload, dict) else None
        if level == _CLIENT_LEVEL:
            ttl = payload.get('portalSessionExpiresInSeconds')
            ttl = ttl if isinstance(ttl, int | float) else 0
            self._client_level_until = self._clock() + max(0, ttl - _LEVEL_MARGIN_S)
        else:
            self._client_level_until = 0.0
        return level if isinstance(level, str) else None

    def _level_confirmed(self) -> bool:
        return self._clock() < self._client_level_until

    def _require(self) -> SessionState:
        if self._state is None or not self._state.authenticated:
            raise NotAuthenticated('no session; complete the login flow first')
        return self._state
