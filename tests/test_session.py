import asyncio
import sys
from pathlib import Path
from urllib.parse import parse_qsl

import httpx
import pytest
import respx
from pydantic import SecretStr

from tbank_api import (
    FileSessionStore,
    LoginChallenge,
    MemorySessionStore,
    NotAuthenticated,
    SessionExpired,
    SessionState,
    TBankClient,
)
from tests.conftest import ID_HOST, MOBILE, ok

TOKEN = {
    'access_token': 'access-2',
    'refresh_token': 'refresh-2',
    'expires_in': 7199,
    'mobile': {'sessionid': 'session-2'},
}


def _form(request: httpx.Request) -> dict[str, str]:
    return dict(parse_qsl(request.content.decode()))


def _stale(state: SessionState) -> SessionState:
    return state.model_copy(update={'minted_at': 0.0})


async def test_fresh_session_is_used_as_is(bank: TBankClient, api: respx.MockRouter) -> None:
    route = api.get(host=MOBILE, path='/v1/accounts_light').respond(
        json=ok([{'id': '1', 'accountType': 'Current'}])
    )
    accounts = await bank.accounts.all()
    assert [a.id for a in accounts] == ['1']
    request = route.calls.last.request
    assert request.headers['Authorization'] == 'Bearer access-1'
    assert request.url.params['sessionid'] == 'session-1'
    assert 'SSO_SESSION' not in request.headers['Cookie']


async def test_stale_token_is_refreshed_once_under_concurrency(
    state: SessionState, api: respx.MockRouter
) -> None:
    store = MemorySessionStore(_stale(state))
    refresh = api.post(host=ID_HOST, path='/auth/token/mobile').respond(json=TOKEN)
    accounts = api.get(host=MOBILE, path='/v1/accounts_light').respond(json=ok([]))

    async with TBankClient(store=store) as bank:
        await asyncio.gather(*(bank.accounts.all() for _ in range(5)))

    assert refresh.call_count == 1
    assert _form(refresh.calls.last.request)['refresh_token'] == 'refresh-1'
    assert accounts.calls.last.request.headers['Authorization'] == 'Bearer access-2'
    assert store.state is not None
    assert store.state.refresh_token.get_secret_value() == 'refresh-2'


async def test_rejected_refresh_falls_back_to_silent_relogin(
    state: SessionState, api: respx.MockRouter
) -> None:
    store = MemorySessionStore(_stale(state))
    token = api.post(host=ID_HOST, path='/auth/token/mobile')
    token.side_effect = [
        httpx.Response(400, json={'error': 'invalid_grant'}),
        httpx.Response(200, json=TOKEN, headers={'set-cookie': 'SSO_SESSION=sso-2; Path=/'}),
    ]
    api.get(host=ID_HOST, path='/auth/authorize').respond(
        json={'cid': 'cid-1'}, headers={'set-cookie': 'SSO_CONVERSATION_CSRF=csrf; Path=/'}
    )
    step = api.post(host=ID_HOST, path='/auth/step').respond(json={'code': 'code-1'})
    api.get(host=MOBILE, path='/v1/accounts_light').respond(json=ok([]))

    async with TBankClient(store=store) as bank:
        await bank.accounts.all()

    assert _form(step.calls.last.request)['step'] == 'fingerprint'
    assert 'SSO_CONVERSATION_CSRF=csrf' in step.calls.last.request.headers['Cookie']
    assert _form(token.calls.last.request)['code'] == 'code-1'
    assert store.state is not None
    assert store.state.sso_cookies['SSO_SESSION'].get_secret_value() == 'sso-2'


async def test_dead_refresh_without_sso_cookie_requires_login(
    state: SessionState, api: respx.MockRouter
) -> None:
    store = MemorySessionStore(_stale(state).model_copy(update={'sso_cookies': {}}))
    api.post(host=ID_HOST, path='/auth/token/mobile').respond(400, json={'error': 'invalid_grant'})
    async with TBankClient(store=store) as bank:
        with pytest.raises(SessionExpired):
            await bank.accounts.all()


async def test_rejected_code_exchange_during_silent_relogin_expires_the_session(
    state: SessionState, api: respx.MockRouter
) -> None:
    store = MemorySessionStore(_stale(state))
    api.post(host=ID_HOST, path='/auth/token/mobile').side_effect = [
        httpx.Response(400, json={'error': 'invalid_grant'}),
        httpx.Response(400, json={'error': 'invalid_request'}),
    ]
    api.get(host=ID_HOST, path='/auth/authorize').respond(json={'cid': 'cid-1'})
    api.post(host=ID_HOST, path='/auth/step').respond(json={'code': 'code-1'})
    async with TBankClient(store=store) as bank:
        with pytest.raises(SessionExpired) as raised:
            await bank.accounts.all()
    assert raised.value.code == 'invalid_request'


async def test_403_raises_the_session_level_and_retries(
    bank: TBankClient, api: respx.MockRouter
) -> None:
    api.routes['ping'].side_effect = [
        httpx.Response(200, json=ok({'accessLevel': 'ANONYMOUS'})),
        httpx.Response(200, json=ok({'accessLevel': 'CLIENT'})),
        httpx.Response(200, json=ok({'accessLevel': 'CLIENT'})),
    ]
    refresh = api.post(host=ID_HOST, path='/auth/token/mobile').respond(json=TOKEN)
    route = api.get(host=MOBILE, path='/v1/accounts_light')
    route.side_effect = [httpx.Response(403), httpx.Response(200, json=ok([]))]

    assert await bank.accounts.all() == []
    assert refresh.call_count == 1
    assert route.calls.last.request.url.params['sessionid'] == 'session-2'


async def test_unauthenticated_client_refuses_calls(api: respx.MockRouter) -> None:
    async with TBankClient() as bank:
        assert not bank.authenticated
        with pytest.raises(NotAuthenticated):
            await bank.accounts.all()


async def test_login_walks_phone_otp_password_complete(api: respx.MockRouter) -> None:
    api.get(host=ID_HOST, path='/auth/authorize').respond(
        json={'cid': 'cid-1'}, headers={'set-cookie': 'SSO_CONVERSATION_CSRF=csrf'}
    )
    step = api.post(host=ID_HOST, path='/auth/step')
    step.side_effect = [
        httpx.Response(200, json={'step': 'otp', 'token': 't1'}),
        httpx.Response(200, json={'step': 'password', 'token': 't2'}),
        httpx.Response(200, json={'step': 'complete'}),
        httpx.Response(200, json={'code': 'code-1'}),
    ]
    api.post(host=ID_HOST, path='/auth/token/mobile').respond(
        json=TOKEN, headers={'set-cookie': 'SSO_SESSION=sso; HttpOnly'}
    )
    store = MemorySessionStore()

    async with TBankClient(store=store) as bank:
        flow = bank.login()
        assert await flow.start('8 999 123 45 67') == LoginChallenge('otp')
        assert await flow.submit('1234') == LoginChallenge('password')
        session = await flow.submit('secret')
        assert isinstance(session, SessionState)
        assert bank.authenticated

    forms = [_form(call.request) for call in step.calls]
    assert forms[0]['phone'] == '+79991234567'
    assert forms[1] == {'step': 'otp', 'otp': '1234', 'token': 't1'}
    assert forms[2] == {'step': 'password', 'password': 'secret', 'token': 't2'}
    assert forms[3] == {'step': 'complete'}
    assert store.state is not None
    assert store.state.session_id.get_secret_value() == 'session-2'
    assert set(store.state.sso_cookies) == {'SSO_CONVERSATION_CSRF', 'SSO_SESSION'}


@pytest.mark.skipif(sys.platform == 'win32', reason='POSIX file modes')
async def test_file_store_is_owner_only(tmp_path: Path, state: SessionState) -> None:
    path = tmp_path / 'nested' / 'session.json'
    await FileSessionStore(path).save(state)
    assert path.stat().st_mode & 0o777 == 0o600


async def test_file_store_round_trip(tmp_path: Path, state: SessionState) -> None:
    path = tmp_path / 'nested' / 'session.json'
    store = FileSessionStore(path)
    assert await store.load() is None
    await store.save(state)
    loaded = await store.load()
    assert loaded is not None
    assert loaded.access_token == SecretStr('access-1')
    assert loaded.to_storage() == state.to_storage()


async def test_client_level_is_checked_once_for_concurrent_calls(
    bank: TBankClient, api: respx.MockRouter
) -> None:
    api.get(host=MOBILE, path='/v1/card_credentials').respond(json=ok({'pan': 'x'}))
    await asyncio.gather(*(bank.cards.credentials('ucid') for _ in range(5)))
    assert api.routes['ping'].call_count == 1
