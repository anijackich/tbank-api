import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode, urlsplit

from tbank_api.protocol.constants import (
    APP_NAME,
    APP_VERSION,
    BASE_QUERY,
    JSON_ACCEPT,
    PLATFORM,
    STRICT_XAPP_HOSTS,
    WIDE_COOKIES,
)
from tbank_api.protocol.device import mobile_user_agent
from tbank_api.protocol.endpoints import BodyKind, Context, Endpoint

type QueryValue = str | Sequence[str]
type Query = Mapping[str, QueryValue]


@dataclass(frozen=True, slots=True)
class Credentials:
    session_id: str
    access_token: str
    device_id: str
    cookie: str = ''


@dataclass(frozen=True, slots=True)
class HttpRequest:
    method: str
    url: str
    headers: Mapping[str, str] = field(default_factory=dict)
    content: bytes = b''


def native_headers(host: str) -> dict[str, str]:
    headers = {
        'X-Lang': 'ru',
        'Accept-Language': 'ru',
        'Accept': JSON_ACCEPT,
        'User-Agent': mobile_user_agent(),
    }
    if urlsplit(host).hostname in STRICT_XAPP_HOSTS:
        headers |= {'X-App-Name': APP_NAME, 'X-App-Version': APP_VERSION, 'X-Platform': PLATFORM}
    return headers


def native_query(creds: Credentials) -> dict[str, str]:
    return {
        **BASE_QUERY,
        'sessionid': creds.session_id,
        'deviceId': creds.device_id,
        'oldDeviceId': creds.device_id,
    }


def build_request(
    endpoint: Endpoint,
    creds: Credentials,
    *,
    query: Query | None = None,
    body: Any = None,
) -> HttpRequest:
    params: dict[str, QueryValue] = dict(endpoint.params)
    headers: dict[str, str] = {}
    if endpoint.context is Context.NATIVE:
        params = {**native_query(creds), **params}
        headers = native_headers(endpoint.host)
    params.update(query or {})
    headers |= endpoint.headers
    headers['Authorization'] = f'Bearer {creds.access_token}'
    if creds.cookie:
        headers['Cookie'] = creds.cookie
    content, content_type = encode_body(endpoint.body, body)
    if content_type:
        headers['Content-Type'] = content_type
    return HttpRequest(
        method=endpoint.method,
        url=f'{endpoint.host}{endpoint.path}?{urlencode(params, doseq=True)}',
        headers=headers,
        content=content,
    )


def encode_body(kind: BodyKind, body: Any) -> tuple[bytes, str | None]:
    match kind:
        case BodyKind.NONE:
            return b'', None
        case BodyKind.JSON:
            return json.dumps(body or {}, ensure_ascii=False).encode(), 'application/json'
        case BodyKind.FORM:
            fields = {
                key: json.dumps(value, ensure_ascii=False)
                if isinstance(value, dict | list)
                else value
                for key, value in (body or {}).items()
            }
            return urlencode(fields).encode(), 'application/x-www-form-urlencoded'


def wide_cookie(cookies: Mapping[str, str]) -> str:
    return '; '.join(f'{name}={cookies[name]}' for name in WIDE_COOKIES if name in cookies)
