import logging

import pytest
import respx

from tbank_api import MemorySessionStore, SessionState, TBankClient, TBankError
from tests.conftest import ID_HOST, MOBILE, ok

LEAKY_GRANT = {
    'accessToken': 'leaked-access',
    'refresh_token': 'leaked-refresh',
    'mobile': {'sessionid': 'leaked-session'},
}


@pytest.mark.parametrize('level', [logging.DEBUG, logging.INFO], ids=['debug', 'info'])
async def test_request_logs_mask_the_session_id(
    bank: TBankClient, api: respx.MockRouter, caplog: pytest.LogCaptureFixture, level: int
) -> None:
    caplog.set_level(level)
    api.get(host=MOBILE, path='/v1/accounts_light').respond(json=ok([]))

    await bank.accounts.all()

    assert any(record.name == 'httpx' for record in caplog.records)
    assert 'sessionid=***' in caplog.text
    assert 'session-1' not in caplog.text


@pytest.mark.parametrize('with_sso', [False, True], ids=['refresh', 'silent-relogin'])
async def test_malformed_token_response_does_not_leak_into_errors(
    state: SessionState,
    api: respx.MockRouter,
    caplog: pytest.LogCaptureFixture,
    with_sso: bool,
) -> None:
    caplog.set_level(logging.DEBUG)
    stale = state.model_copy(update={'minted_at': 0.0})
    store = MemorySessionStore(stale if with_sso else stale.model_copy(update={'sso_cookies': {}}))
    api.post(host=ID_HOST, path='/auth/token/mobile').respond(json=LEAKY_GRANT)
    api.get(host=ID_HOST, path='/auth/authorize').respond(json={'cid': 'cid-1'})
    api.post(host=ID_HOST, path='/auth/step').respond(json={'code': 'code-1'})

    async with TBankClient(store=store) as bank:
        with pytest.raises(TBankError) as raised:
            await bank.accounts.all()

    assert 'accessToken' in str(raised.value)
    assert 'leaked' not in str(raised.value)
    assert 'leaked' not in caplog.text
