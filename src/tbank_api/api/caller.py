from collections.abc import Callable
from typing import Any

import httpx

from tbank_api.auth.manager import SessionManager
from tbank_api.protocol.endpoints import Endpoint
from tbank_api.protocol.envelope import unwrap
from tbank_api.protocol.request import Credentials, HttpRequest, Query, build_request
from tbank_api.transport.http import HttpTransport

_SESSION_LEVEL_DENIED = 403


class ApiCaller:
    def __init__(self, transport: HttpTransport, sessions: SessionManager) -> None:
        self._transport = transport
        self._sessions = sessions

    async def get_json(
        self, endpoint: Endpoint, *, query: Query | None = None, body: Any = None
    ) -> Any:
        response = await self._send(endpoint, query, body)
        return unwrap(response.status_code, response.content)

    async def get_bytes(self, endpoint: Endpoint, *, query: Query | None = None) -> bytes:
        response = await self._send(endpoint, query, None)
        if not response.is_success:
            unwrap(response.status_code, response.content)
        return response.content

    async def send_once(self, build: Callable[[Credentials], HttpRequest]) -> httpx.Response:
        credentials = await self._sessions.ensure_client_level()
        return await self._transport.send(build(credentials))

    async def _send(self, endpoint: Endpoint, query: Query | None, body: Any) -> httpx.Response:
        credentials = await (
            self._sessions.ensure_client_level()
            if endpoint.client_level
            else self._sessions.ensure_fresh()
        )
        response = await self._transport.send(
            build_request(endpoint, credentials, query=query, body=body)
        )
        if response.status_code == _SESSION_LEVEL_DENIED:
            raised = await self._sessions.raise_level()
            if raised != credentials:
                response = await self._transport.send(
                    build_request(endpoint, raised, query=query, body=body)
                )
        return response
