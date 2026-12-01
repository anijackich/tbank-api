import base64
import json
from collections.abc import Mapping
from typing import Final
from urllib.parse import urlencode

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
from tbank_api.protocol.request import HttpRequest, wide_cookie

AUTHORIZE_PATH: Final = '/auth/authorize'
STEP_PATH: Final = '/auth/step'
TOKEN_PATH: Final = '/auth/token/mobile'
REDIRECT_URI: Final = 'mobile://'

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
_CONVERSATION_QUERY: Final = {'ccc': 'true', 'cpswc': 'true'}
_CONVERSATION_HEADERS: Final = {'Accept': 'application/json', 'User-Agent': OAUTH_USER_AGENT}
_TOKEN_HEADERS: Final = {
    'Authorization': 'Basic ' + base64.b64encode(f'{CLIENT_ID}:'.encode()).decode(),
    'Accept': 'application/json',
    'X-SSO-No-Adapter': 'true',
    'Content-Type': _FORM,
    'User-Agent': OAUTH_USER_AGENT,
}
_REFRESH_HEADERS: Final = {**_TOKEN_HEADERS, 'x-lang': 'ru'}


def cookie_header(cookies: Mapping[str, str]) -> str:
    return '; '.join(f'{name}={value}' for name, value in cookies.items())


def authorize_request(device_id: str, state: str, cookies: Mapping[str, str]) -> HttpRequest:
    query = {
        'claims': _CLAIMS,
        'client_version': CLIENT_VERSION,
        'state': state,
        'redirect_uri': REDIRECT_URI,
        'response_type': 'code',
        'cpswc': 'true',
        'device_id': device_id,
        'client_id': CLIENT_ID,
        'ccc': 'true',
        'response_mode': 'json',
        'display': 'json',
        'vendor': VENDOR,
    }
    return _request('GET', AUTHORIZE_PATH, query, _CONVERSATION_HEADERS, cookie_header(cookies))


def step_request(cid: str, form: Mapping[str, str], cookies: Mapping[str, str]) -> HttpRequest:
    return _request(
        'POST',
        STEP_PATH,
        {'cid': cid, **_CONVERSATION_QUERY},
        _CONVERSATION_HEADERS,
        cookie_header(cookies),
        form,
    )


def code_grant_request(code: str, device_id: str, cookies: Mapping[str, str]) -> HttpRequest:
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
        'redirect_uri': REDIRECT_URI,
    }
    return _request(
        'POST', TOKEN_PATH, _CONVERSATION_QUERY, _TOKEN_HEADERS, cookie_header(cookies), form
    )


def refresh_grant_request(
    refresh_token: str, device_id: str, fingerprint: str, sso_cookies: Mapping[str, str]
) -> HttpRequest:
    form = {
        'grant_type': 'refresh_token',
        'refresh_token': refresh_token,
        'device_id': device_id,
        'appName': APP_NAME,
        'appVersion': APP_VERSION,
        'origin': ORIGIN,
        'platform': PLATFORM,
        'vendor': VENDOR,
        'client_version': CLIENT_VERSION,
        'fingerprint': fingerprint,
    }
    return _request('POST', TOKEN_PATH, {}, _REFRESH_HEADERS, wide_cookie(sso_cookies), form)


def _request(
    method: str,
    path: str,
    query: Mapping[str, str],
    headers: Mapping[str, str],
    cookie: str,
    form: Mapping[str, str] | None = None,
) -> HttpRequest:
    all_headers = dict(headers)
    if form is not None:
        all_headers['Content-Type'] = _FORM
    if cookie:
        all_headers['Cookie'] = cookie
    url = f'{ID_API}{path}?{urlencode(query)}' if query else f'{ID_API}{path}'
    body = urlencode(form).encode() if form is not None else b''
    return HttpRequest(method, url, all_headers, body)
