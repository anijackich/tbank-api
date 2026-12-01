import base64
import hashlib
import hmac
import json
from decimal import Decimal
from urllib.parse import parse_qsl, urlsplit

import pytest

from tbank_api import DeviceProfile, InvalidAmount, InvalidPhone, SessionExpired
from tbank_api.errors import ApiError, UnreadableResponse
from tbank_api.protocol import endpoints as ep
from tbank_api.protocol.constants import APP_VERSION
from tbank_api.protocol.envelope import ConfirmationPending, unwrap
from tbank_api.protocol.formats import normalize_amount, normalize_phone, wire_amount
from tbank_api.protocol.oidc import code_grant_request, refresh_grant_request
from tbank_api.protocol.pay import build_confirm_request, build_pay_request, sign
from tbank_api.protocol.request import Credentials, build_request
from tests.conftest import fixture

CREDS = Credentials(
    session_id='session-1', access_token='access-1', device_id='DEVICE-ID', cookie='a=b'
)


def _query(url: str) -> dict[str, str]:
    return dict(parse_qsl(urlsplit(url).query))


class TestPayRequest:
    def test_matches_the_captured_request_shape(self) -> None:
        capture = fixture('transfer')
        request = build_pay_request(CREDS, DeviceProfile(), capture['pay_parameters'])

        query = _query(request.url)
        assert sorted(query) == capture['query_keys']
        assert {k: query[k] for k in capture['query_static']} == capture['query_static']

        form = dict(parse_qsl(request.content.decode()))
        assert set(form) <= set(capture['form_keys'])
        assert json.loads(form['payParameters']) == capture['pay_parameters']

    def test_signature_covers_exactly_what_is_sent(self) -> None:
        request = build_pay_request(CREDS, DeviceProfile(), {'provider': 'p2p-anybank'})
        query = urlsplit(request.url).query
        message = f'POST\n/v1/pay\n{query}\n{request.content.decode()}'
        expected = hmac.new(b'session-1', message.encode(), hashlib.sha256).digest()
        assert request.headers['x-api-signature'] == base64.b64encode(expected).decode()

    def test_headers_describe_the_ios_device(self) -> None:
        headers = build_pay_request(CREDS, DeviceProfile(), {}).headers
        assert headers['User-Agent'].startswith('iPhone/iOS(')
        assert headers['Authorization'] == 'Bearer access-1'
        assert headers['Cookie'] == 'a=b'

    def test_app_version_is_frozen_to_the_signed_capture(self) -> None:
        assert fixture('transfer')['query_static']['appVersion'] == APP_VERSION

    def test_device_profile_is_configurable(self) -> None:
        device = DeviceProfile(screen_width=1170, language='ru-RU')
        query = _query(build_pay_request(CREDS, device, {}).url)
        assert query['device_screen_width'] == '1170'
        assert query['language'] == 'ru-RU'


def test_sign_uses_the_versioned_path_tail() -> None:
    expected = base64.b64encode(
        hmac.new(b'k', b'POST\n/v1/pay\nq=1', hashlib.sha256).digest()
    ).decode()
    assert sign('k', 'POST', '/api/v1/pay', 'q=1', '') == expected


def test_confirm_is_neither_signed_nor_bearer_authorised() -> None:
    request = build_confirm_request(
        CREDS,
        DeviceProfile(),
        ticket='ticket-1',
        code='1234',
        initial_operation='pay',
        confirmation_type='SMSBYID',
    )
    assert 'Authorization' not in request.headers
    assert 'x-api-signature' not in request.headers
    form = dict(parse_qsl(request.content.decode()))
    assert form['secretValue'] == '1234'
    assert form['initialOperationTicket'] == 'ticket-1'
    assert _query(request.url) == {'sessionid': 'session-1', 'ccc': 'true', 'cpswc': 'true'}


class TestTokenRequests:
    COOKIES = {'SSO_CONVERSATION_CSRF': 'csrf', 'SSO_SESSION': 'sso', 'api_sso_id': 'sso-id'}

    @staticmethod
    def _form(content: bytes) -> dict[str, str]:
        return dict(parse_qsl(content.decode()))

    def test_code_grant_continues_the_login_conversation(self) -> None:
        request = code_grant_request('code-1', 'DEVICE-ID', self.COOKIES)
        assert request.url == 'https://id.t-bank-app.ru/auth/token/mobile?ccc=true&cpswc=true'
        assert request.headers['Authorization'].startswith('Basic ')
        assert (
            request.headers['Cookie']
            == 'SSO_CONVERSATION_CSRF=csrf; SSO_SESSION=sso; api_sso_id=sso-id'
        )
        assert 'x-lang' not in request.headers
        form = self._form(request.content)
        assert form['grant_type'] == 'authorization_code'
        assert form['code'] == 'code-1'
        assert form['redirect_uri'] == 'mobile://'

    def test_refresh_grant_sends_only_wide_cookies_and_the_fingerprint(self) -> None:
        request = refresh_grant_request('refresh-1', 'DEVICE-ID', '{"f":1}', self.COOKIES)
        assert request.url == 'https://id.t-bank-app.ru/auth/token/mobile'
        assert request.headers['Authorization'].startswith('Basic ')
        assert request.headers['Cookie'] == 'api_sso_id=sso-id'
        assert request.headers['x-lang'] == 'ru'
        form = self._form(request.content)
        assert form['grant_type'] == 'refresh_token'
        assert form['refresh_token'] == 'refresh-1'
        assert form['fingerprint'] == '{"f":1}'

    def test_both_grants_identify_the_app_alike(self) -> None:
        code = self._form(code_grant_request('c', 'DEVICE-ID', {}).content)
        refresh = self._form(refresh_grant_request('r', 'DEVICE-ID', 'f', {}).content)
        common_code = {
            k: v for k, v in code.items() if k not in {'grant_type', 'code', 'redirect_uri'}
        }
        common_refresh = {
            k: v
            for k, v in refresh.items()
            if k not in {'grant_type', 'refresh_token', 'fingerprint'}
        }
        assert common_code == common_refresh


class TestBuildRequest:
    def test_native_context_and_auth(self) -> None:
        request = build_request(ep.OPERATIONS, CREDS, query={'start': '1'})
        query = _query(request.url)
        assert query['sessionid'] == 'session-1'
        assert query['deviceId'] == query['oldDeviceId'] == 'DEVICE-ID'
        assert query['appVersion'] == APP_VERSION
        assert query['start'] == '1'
        assert request.headers['Authorization'] == 'Bearer access-1'
        assert 'X-App-Name' not in request.headers

    def test_strict_hosts_get_app_headers(self) -> None:
        request = build_request(ep.PORTFOLIO_STATISTICS, CREDS)
        assert request.headers['X-App-Name'] == 'mobile'

    def test_bare_context_sends_only_its_own_params(self) -> None:
        query = _query(build_request(ep.USER_INFO, CREDS).url)
        assert query == {'ccc': 'true', 'cpswc': 'true', 'client_id': 'gorod-app'}

    def test_repeated_params(self) -> None:
        query = {'account': ['1;RUB', '1;USD']}
        request = build_request(ep.ACCOUNT_REQUISITES, CREDS, query=query)
        assert urlsplit(request.url).query.count('account=') == 2

    def test_form_body_json_encodes_nested_values(self) -> None:
        request = build_request(ep.PAYMENT_COMMISSION, CREDS, body={'payParameters': {'a': 1}})
        assert dict(parse_qsl(request.content.decode())) == {'payParameters': '{"a": 1}'}
        assert request.headers['Content-Type'] == 'application/x-www-form-urlencoded'


class TestEnvelope:
    def test_unwraps_payload(self) -> None:
        assert unwrap(200, b'{"resultCode":"OK","payload":[1]}') == [1]

    def test_ok_spelling_is_case_insensitive(self) -> None:
        body = b'{"ResultCode":"Ok","Payload":1}'
        assert unwrap(200, body) == {'ResultCode': 'Ok', 'Payload': 1}

    def test_result_code_error(self) -> None:
        with pytest.raises(ApiError) as exc:
            unwrap(200, b'{"resultCode":"INVALID_REQUEST_DATA","errorMessage":"bad"}')
        assert (exc.value.code, exc.value.message) == ('INVALID_REQUEST_DATA', 'bad')

    @pytest.mark.parametrize(
        ('status', 'body'),
        [
            (200, b'{"resultCode":"INSUFFICIENT_PRIVILEGES_SESSION"}'),
            (400, b'{"error":"invalid_grant"}'),
            (401, b'{"message":"no"}'),
            (403, b''),
        ],
    )
    def test_session_errors(self, status: int, body: bytes) -> None:
        with pytest.raises(SessionExpired):
            unwrap(status, body)

    def test_http_error_with_neutral_body_is_not_data(self) -> None:
        with pytest.raises(ApiError, match='FAQ_NOT_FOUND'):
            unwrap(404, b'{"errorCode":"FAQ_NOT_FOUND"}')

    def test_unreadable_success_is_an_unknown_outcome(self) -> None:
        with pytest.raises(UnreadableResponse):
            unwrap(200, b'<html>proxy</html>')

    def test_waiting_confirmation_is_resumable(self) -> None:
        body = {
            'resultCode': 'WAITING_CONFIRMATION',
            'operationTicket': 'ticket-1',
            'initialOperation': 'pay',
            'confirmations': ['SMSBYID'],
            'confirmationData': {'SMSBYID': {'codeLength': 4, 'paymentId': 'p-1'}},
        }
        with pytest.raises(ConfirmationPending) as exc:
            unwrap(200, json.dumps(body).encode())
        pending = exc.value.pending
        assert (pending.ticket, pending.confirmation_type, pending.code_length) == (
            'ticket-1',
            'SMSBYID',
            4,
        )
        assert pending.payment_id == 'p-1'


class TestFormats:
    @pytest.mark.parametrize(
        ('raw', 'expected'),
        [
            ('+7 999 123-45-67', '+79991234567'),
            ('89991234567', '+79991234567'),
            ('9991234567', '+79991234567'),
        ],
    )
    def test_phone(self, raw: str, expected: str) -> None:
        assert normalize_phone(raw) == expected

    def test_bad_phone(self) -> None:
        with pytest.raises(InvalidPhone):
            normalize_phone('12345')

    def test_amount_rounds_half_up_on_the_decimal_value(self) -> None:
        assert normalize_amount('100.005') == Decimal('100.01')

    @pytest.mark.parametrize('value', ['0', '-1', 'NaN', 'Infinity', 'abc'])
    def test_amount_rejects(self, value: str) -> None:
        with pytest.raises(InvalidAmount):
            normalize_amount(value)

    def test_whole_amounts_go_out_as_integers(self) -> None:
        assert wire_amount(Decimal('1000.00')) == 1000
        assert isinstance(wire_amount(Decimal('1000.00')), int)
        assert wire_amount(Decimal('12.5')) == 12.5
