import base64
import json
import uuid
from collections.abc import Mapping
from typing import Any, Final
from urllib.parse import urlencode

import httpx

from tbank_api.auth.state import SessionState, TokenGrant
from tbank_api.errors import ApiError, LoginError
from tbank_api.protocol.constants import (
    APP_NAME,
    APP_VERSION,
    CLIENT_ID,
    CLIENT_VERSION,
    ID_API,
    OAUTH_USER_AGENT,
    ORIGIN,
    PLATFORM,
    VENDOR,
)
from tbank_api.protocol.envelope import excerpt, unwrap
from tbank_api.protocol.request import HttpRequest, wide_cookie
from tbank_api.transport.http import HttpTransport

type Cookies = dict[str, str]

_CLAIMS: Final = json.dumps(
    {
        'id_token': {
            'given_name': {'essential': True},
            'phone_number': {'essential': True},
            'picture': {'essential': True},
            'api_sso_id': {'essential': True},
        }
    },
    separators=(',', ':'),
)
_FORM: Final = 'application/x-www-form-urlencoded'
_BASIC_AUTH: Final = 'Basic ' + base64.b64encode(f'{CLIENT_ID}:'.encode()).decode()
_STEP_QUERY: Final = {'ccc': 'true', 'cpswc': 'true'}


def cookie_header(cookies: Mapping[str, str]) -> str:
    return '; '.join(f'{name}={value}' for name, value in cookies.items())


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
        params = {
            'claims': _CLAIMS,
            'client_version': CLIENT_VERSION,
            'state': str(uuid.uuid4()).upper(),
            'redirect_uri': 'mobile://',
            'response_type': 'code',
            'cpswc': 'true',
            'device_id': device_id,
            'client_id': CLIENT_ID,
            'ccc': 'true',
            'response_mode': 'json',
            'display': 'json',
            'vendor': VENDOR,
        }
        response = await self._send('GET', '/auth/authorize', params, cookies)
        data = self._json(response)
        if not (cid := data.get('cid')):
            raise LoginError('NO_CID', excerpt(json.dumps(data, ensure_ascii=False)))
        return str(cid), merge_set_cookies(cookies, response)

    async def step(
        self, cid: str, form: Mapping[str, str], cookies: Cookies
    ) -> tuple[dict[str, Any], Cookies]:
        response = await self._send(
            'POST', '/auth/step', {'cid': cid, **_STEP_QUERY}, cookies, form=form
        )
        return self._json(response), merge_set_cookies(cookies, response)

    async def exchange_code(
        self, code: str, device_id: str, cookies: Cookies
    ) -> tuple[TokenGrant, Cookies]:
        form = {
            'device_id': device_id,
            'client_version': CLIENT_VERSION,
            'grant_type': 'authorization_code',
            'appVersion': APP_VERSION,
            'origin': ORIGIN,
            'vendor': VENDOR,
            'code': code,
            'platform': PLATFORM,
            'appName': APP_NAME,
            'redirect_uri': 'mobile://',
        }
        response = await self._send(
            'POST', '/auth/token/mobile', _STEP_QUERY, cookies, form=form, token=True
        )
        return self._grant(response), merge_set_cookies(cookies, response)

    async def refresh(self, state: SessionState) -> TokenGrant:
        form = {
            'grant_type': 'refresh_token',
            'refresh_token': state.refresh_token.get_secret_value(),
            'device_id': state.device_id,
            'appName': APP_NAME,
            'appVersion': APP_VERSION,
            'origin': ORIGIN,
            'platform': PLATFORM,
            'vendor': VENDOR,
            'client_version': CLIENT_VERSION,
            'fingerprint': state.fingerprint,
        }
        cookie = wide_cookie(state.plain_sso_cookies())
        response = await self._transport.send(
            HttpRequest(
                'POST',
                f'{ID_API}/auth/token/mobile',
                {**_token_headers(), 'x-lang': 'ru', **({'Cookie': cookie} if cookie else {})},
                urlencode(form).encode(),
            )
        )
        return self._grant(response)

    async def _send(
        self,
        method: str,
        path: str,
        query: Mapping[str, str],
        cookies: Cookies,
        *,
        form: Mapping[str, str] | None = None,
        token: bool = False,
    ) -> httpx.Response:
        headers = (
            _token_headers()
            if token
            else {
                'Accept': 'application/json',
                'User-Agent': OAUTH_USER_AGENT,
            }
        )
        if form is not None:
            headers['Content-Type'] = _FORM
        if cookies:
            headers['Cookie'] = cookie_header(cookies)
        return await self._transport.send(
            HttpRequest(
                method,
                f'{ID_API}{path}?{urlencode(query)}',
                headers,
                urlencode(form).encode() if form is not None else b'',
            )
        )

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
        data = unwrap(response.status_code, response.content)
        if not isinstance(data, dict) or 'access_token' not in data:
            raise ApiError('NOT_A_TOKEN_RESPONSE', excerpt(str(data)))
        return TokenGrant.model_validate(data)


def _token_headers() -> dict[str, str]:
    return {
        'Authorization': _BASIC_AUTH,
        'Accept': 'application/json',
        'X-SSO-No-Adapter': 'true',
        'Content-Type': _FORM,
        'User-Agent': OAUTH_USER_AGENT,
    }
