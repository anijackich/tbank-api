import json
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
import respx
from pydantic import SecretStr

from tbank_api import MemorySessionStore, SessionState, TBankClient

FIXTURES = Path(__file__).parent / 'fixtures'
MOBILE = 'api.t-bank-app.ru'
ID_HOST = 'id.t-bank-app.ru'


def fixture(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / f'{name}.json').read_text(encoding='utf-8'))
    return data


def ok(payload: Any) -> dict[str, Any]:
    return {'resultCode': 'OK', 'payload': payload}


@pytest.fixture
def state() -> SessionState:
    return SessionState(
        device_id='DEVICE-ID',
        fingerprint='{"tDeviceId":"DEVICE-ID"}',
        session_id=SecretStr('session-1'),
        access_token=SecretStr('access-1'),
        refresh_token=SecretStr('refresh-1'),
        minted_at=time.time(),
        sso_cookies={'SSO_SESSION': SecretStr('sso'), 'api_sso_id': SecretStr('sso-id')},
    )


@pytest.fixture
def store(state: SessionState) -> MemorySessionStore:
    return MemorySessionStore(state)


@pytest.fixture
def api() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        router.post(host=MOBILE, path='/v1/ping', name='ping').respond(
            json=ok({'accessLevel': 'CLIENT', 'portalSessionExpiresInSeconds': 600})
        )
        yield router


@pytest.fixture
async def bank(store: MemorySessionStore, api: respx.MockRouter) -> AsyncIterator[TBankClient]:
    async with TBankClient(store=store) as client:
        yield client
