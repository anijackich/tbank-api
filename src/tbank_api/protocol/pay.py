import base64
import hashlib
import hmac
import json
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote, urlencode

from tbank_api.protocol.constants import (
    APP_NAME,
    APP_VERSION,
    CONNECTION_TYPE,
    IOS_VERSION,
    NATIVE_ACCEPT,
    ORIGIN,
    PLATFORM,
)
from tbank_api.protocol.device import DeviceProfile, mobile_user_agent
from tbank_api.protocol.endpoints import CONFIRM, PAY
from tbank_api.protocol.request import Credentials, HttpRequest, native_headers, native_query

_FORM_CONTENT_TYPE = 'application/x-www-form-urlencoded; charset=utf-8;'


def sign(key: str, method: str, path: str, query: str, body: str) -> str:
    match = re.search(r'(/v\d+.*)$', path)
    message = '\n'.join(
        part for part in (method, match.group(1) if match else path, query, body) if part
    )
    digest = hmac.new(key.encode(), message.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode('ascii')


def encode_pay_parameters(device: DeviceProfile, pay_parameters: Mapping[str, Any]) -> str:
    payload = quote(json.dumps(pay_parameters, ensure_ascii=False))
    return f'{urlencode(device.pay_block())}&payParameters={payload}'


def build_pay_request(
    creds: Credentials, device: DeviceProfile, pay_parameters: Mapping[str, Any]
) -> HttpRequest:
    query = urlencode({**native_query(creds), **device.pay_block()}, safe='%/,:')
    body = encode_pay_parameters(device, pay_parameters)
    headers = native_headers(PAY.host) | {
        'Accept': NATIVE_ACCEPT,
        'Authorization': f'Bearer {creds.access_token}',
        'x-api-signature': sign(creds.session_id, 'POST', PAY.path, query, body),
        'Content-Type': _FORM_CONTENT_TYPE,
    }
    if creds.cookie:
        headers['Cookie'] = creds.cookie
    return HttpRequest('POST', f'{PAY.host}{PAY.path}?{query}', headers, body.encode())


def build_confirm_request(
    creds: Credentials,
    device: DeviceProfile,
    *,
    ticket: str,
    code: str,
    initial_operation: str,
    confirmation_type: str,
) -> HttpRequest:
    fields = {
        'deviceId': creds.device_id,
        'initialOperation': initial_operation,
        'confirmationType': confirmation_type,
        'appVersion': APP_VERSION,
        'mobile_device_model': device.model,
        'mobile_device_os_version': IOS_VERSION,
        'secretValue': code,
        'root_flag': 'false',
        'screen_height': str(device.screen_height),
        'appName': APP_NAME,
        'fingerprint': device.credentials_fingerprint(),
        'connectionType': CONNECTION_TYPE,
        'device_type': 'phone',
        'origin': ORIGIN,
        'screen_dpi': '3',
        'device_location_availability': 'when_user',
        'mobile_device_os': 'iOS',
        'longitude': device.longitude,
        'latitude': device.latitude,
        'platform': PLATFORM,
        'initialOperationTicket': ticket,
        'screen_width': str(device.screen_width),
    }
    query = urlencode({'sessionid': creds.session_id, 'ccc': 'true', 'cpswc': 'true'})
    headers = {
        'Content-Type': _FORM_CONTENT_TYPE,
        'Accept': NATIVE_ACCEPT,
        'X-Lang': 'ru',
        'Accept-Language': 'ru',
        'User-Agent': mobile_user_agent(),
    }
    if creds.cookie:
        headers['Cookie'] = creds.cookie
    return HttpRequest(
        'POST', f'{CONFIRM.host}{CONFIRM.path}?{query}', headers, urlencode(fields).encode()
    )
