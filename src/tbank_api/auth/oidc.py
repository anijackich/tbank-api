import uuid
from collections.abc import Mapping
from typing import Any

import httpx

from tbank_api.auth.state import SessionState, TokenGrant
from tbank_api.errors import ApiError, LoginError
from tbank_api.protocol.envelope import excerpt, payload_shape, unwrap
from tbank_api.protocol.oidc import (
    authorize_request,
    code_grant_request,
    refresh_grant_request,
    step_request,
)
from tbank_api.transport.http import HttpTransport

type Cookies = dict[str, str]


def merge_set_cookies(cookies: Mapping[str, str], response: httpx.Response) -> Cookies:
    merged = dict(cookies)
    for header in response.headers.get_list('set-cookie'):
        name, _, value = header.split(';', 1)[0].partition('=')
        if name := name.strip():
            if value:
                merged[name] = value
            else:
                merged.pop(name, None)
    return merged


class IdApi:
    def __init__(self, transport: HttpTransport) -> None:
        self._transport = transport

    async def authorize(self, device_id: str, cookies: Cookies) -> tuple[str, Cookies]:
        state = str(uuid.uuid4()).upper()
        response = await self._transport.send(authorize_request(device_id, state, cookies))
        data = self._json(response)
        if not (cid := data.get('cid')):
            raise LoginError('NO_CID', payload_shape(data))
        return str(cid), merge_set_cookies(cookies, response)

    async def step(
        self, cid: str, form: Mapping[str, str], cookies: Cookies
    ) -> tuple[dict[str, Any], Cookies]:
        response = await self._transport.send(step_request(cid, form, cookies))
        return self._json(response), merge_set_cookies(cookies, response)

    async def exchange_code(
        self, code: str, device_id: str, cookies: Cookies
    ) -> tuple[TokenGrant, Cookies]:
        response = await self._transport.send(code_grant_request(code, device_id, cookies))
        return self._grant(response), merge_set_cookies(cookies, response)

    async def refresh(self, state: SessionState) -> TokenGrant:
        request = refresh_grant_request(
            state.refresh_token.get_secret_value(),
            state.device_id,
            state.fingerprint,
            state.plain_sso_cookies(),
        )
        return self._grant(await self._transport.send(request))

    @staticmethod
    def _json(response: httpx.Response) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError:
            raise LoginError(
                f'HTTP_{response.status_code}', excerpt(response.text), status=response.status_code
            ) from None
        if not isinstance(data, dict):
            raise LoginError('UNEXPECTED_RESPONSE', excerpt(response.text))
        if error := data.get('error'):
            message = str(data.get('error_description') or data.get('errorMessage') or '')
            raise LoginError(str(error), message, status=response.status_code)
        return data

    @staticmethod
    def _grant(response: httpx.Response) -> TokenGrant:
        try:
            data = unwrap(response.status_code, response.content)
        except ApiError as exc:
            raise LoginError(exc.code, exc.message, status=exc.status) from exc
        if not isinstance(data, dict) or 'access_token' not in data:
            raise LoginError('NOT_A_TOKEN_RESPONSE', payload_shape(data))
        return TokenGrant.model_validate(data)
