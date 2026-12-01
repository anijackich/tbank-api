import json
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qsl

import httpx
import pytest
import respx

from tbank_api import (
    AwaitingConfirmation,
    BillPayment,
    InvalidAmount,
    LegalTransfer,
    NoSourceAccount,
    PaymentCompleted,
    PaymentOutcomeUnknown,
    ProviderFieldsInvalid,
    SbpTransfer,
    TBankClient,
    UnexpectedResponse,
)
from tests.conftest import MOBILE, fixture, ok

SOURCE = '0000000000'


def _form(request: httpx.Request) -> dict[str, str]:
    return dict(parse_qsl(request.content.decode()))


def _pay_parameters(request: httpx.Request) -> dict[str, Any]:
    parameters: dict[str, Any] = json.loads(_form(request)['payParameters'])
    return parameters


@pytest.fixture
def recipients(api: respx.MockRouter) -> dict[str, Any]:
    capture = fixture('recipient')

    def answer(request: httpx.Request) -> httpx.Response:
        source = request.url.params['pointerSource']
        return httpx.Response(200, json=ok(capture[source]['payload']))

    api.get(host=MOBILE, path='/v1/get_requisites').mock(side_effect=answer)
    return capture


@pytest.fixture
def commission(api: respx.MockRouter) -> respx.Route:
    return api.post(host=MOBILE, path='/v1/payment_commission').respond(
        json=ok(fixture('transfer_legal')['commission_response'])
    )


async def test_sbp_transfer_to_a_tbank_client_matches_the_captured_pay(
    bank: TBankClient,
    api: respx.MockRouter,
    recipients: dict[str, Any],
    commission: respx.Route,
) -> None:
    internal = next(
        r for r in await bank.payments.resolve_recipient(recipients['phone']) if r.is_tbank
    )
    prepared = await bank.payments.prepare(
        SbpTransfer(
            phone=recipients['phone'],
            amount=Decimal(1000),
            recipient=internal,
            source_account=SOURCE,
        )
    )
    commission_parameters = json.loads(_form(commission.calls.last.request)['payParameters'])
    assert commission_parameters['paymentType'] == 'Transfer'

    pay_response = ok(fixture('transfer')['pay_response'])
    pay = api.post(host=MOBILE, path='/v1/pay').respond(json=pay_response)
    result = await bank.payments.execute(prepared, idempotency_key='1700000000000')

    expected = recipients['internal_pay']['pay_parameters']
    assert _pay_parameters(pay.calls.last.request) == expected
    assert isinstance(result, PaymentCompleted)
    assert result.payment_id == '100000000001'
    assert result.commission is not None and result.commission.value == 0


async def test_several_banks_without_default_are_refused(
    bank: TBankClient, recipients: dict[str, Any], commission: respx.Route
) -> None:
    from tbank_api import AmbiguousRecipient

    with pytest.raises(AmbiguousRecipient):
        await bank.payments.prepare(
            SbpTransfer(phone=recipients['phone'], amount=Decimal(10), source_account=SOURCE)
        )
    assert commission.call_count == 0


async def test_message_reaches_the_recipient(
    bank: TBankClient, api: respx.MockRouter, recipients: dict[str, Any], commission: respx.Route
) -> None:
    candidates = await bank.payments.resolve_recipient(recipients['phone'])
    prepared = await bank.payments.prepare(
        SbpTransfer(
            phone=recipients['phone'],
            amount=Decimal(10),
            recipient=candidates[-1],
            message='за обед',
            source_account=SOURCE,
        )
    )
    assert prepared.pay_parameters['providerFields']['message'] == 'за обед'
    assert prepared.pay_parameters['providerFields']['bankMemberId']


async def test_legal_transfer_from_qr_with_confirmation(
    bank: TBankClient, api: respx.MockRouter, commission: respx.Route
) -> None:
    capture = fixture('transfer_legal')
    api.get(host=MOBILE, path='/providers/compatible/filter').respond(
        json=ok({'providers': [capture['provider_catalogue']]})
    )
    qr = bank.payments.parse_qr(capture['qr'])
    comment = capture['commission_request']['providerFields']['comment']
    requisites = {**qr.requisites, 'comment': comment}
    assert qr.amount is not None
    prepared = await bank.payments.prepare(
        LegalTransfer(amount=qr.amount, requisites=requisites, from_qr=True, source_account=SOURCE)
    )

    pay = api.post(host=MOBILE, path='/v1/pay').respond(
        json={
            'resultCode': 'WAITING_CONFIRMATION',
            'operationTicket': 'ticket-1',
            'confirmations': ['SMSBYID'],
            'confirmationData': {'SMSBYID': {'codeLength': 4, 'paymentId': 'p-1'}},
        }
    )
    pending = await bank.payments.execute(prepared, idempotency_key='1700000000000')
    assert isinstance(pending, AwaitingConfirmation)
    assert _pay_parameters(pay.calls.last.request) == capture['pay_parameters']

    confirm = api.post(host=MOBILE, path='/v1/confirm').respond(json=ok(capture['pay_response']))
    done = await bank.payments.confirm(pending, '1234')
    assert isinstance(done, PaymentCompleted)
    assert done.idempotency_key == '1700000000000'
    assert _form(confirm.calls.last.request)['initialOperationTicket'] == 'ticket-1'


async def test_invalid_requisites_never_reach_the_bank(
    bank: TBankClient, api: respx.MockRouter, commission: respx.Route
) -> None:
    capture = fixture('transfer_legal')
    api.get(host=MOBILE, path='/providers/compatible/filter').respond(
        json=ok({'providers': [capture['provider_catalogue']]})
    )
    requisites = {**capture['commission_request']['providerFields'], 'bankBik': '1'}
    with pytest.raises(ProviderFieldsInvalid):
        await bank.payments.prepare(
            LegalTransfer(amount=Decimal(1), requisites=requisites, source_account=SOURCE)
        )
    assert commission.call_count == 0


async def test_bill_amount_outside_provider_limits_is_refused(
    bank: TBankClient, api: respx.MockRouter
) -> None:
    provider = {
        'id': 'mts',
        'fields': [
            {
                'id': 'phone',
                'name': 'Телефон',
                'regexp': r'\d{10}',
                'usageTypes': [{'code': 'Pay', 'required': True}],
            }
        ],
    }
    api.get(host=MOBILE, path='/providers/compatible/filter').respond(
        json=ok({'providers': [provider]})
    )
    commission = api.post(host=MOBILE, path='/v1/payment_commission').respond(
        json=ok({'minAmount': 10, 'maxAmount': 15000})
    )
    order = BillPayment(
        provider_id='mts', fields={'phone': '9991234567'}, amount=Decimal(5), source_account=SOURCE
    )
    with pytest.raises(InvalidAmount):
        await bank.payments.prepare(order)
    assert json.loads(_form(commission.calls.last.request)['payParameters'])['paymentType'] == (
        'Payment'
    )


@pytest.mark.parametrize(
    'failure',
    [httpx.ConnectTimeout('timeout'), httpx.Response(502), httpx.Response(200, text='<html>')],
)
async def test_unobserved_payment_outcome_is_reported_as_unknown(
    bank: TBankClient,
    api: respx.MockRouter,
    recipients: dict[str, Any],
    commission: respx.Route,
    failure: Exception | httpx.Response,
) -> None:
    candidates = await bank.payments.resolve_recipient(recipients['phone'])
    prepared = await bank.payments.prepare(
        SbpTransfer(
            phone=recipients['phone'],
            amount=Decimal(10),
            recipient=candidates[0],
            source_account=SOURCE,
        )
    )
    api.post(host=MOBILE, path='/v1/pay').mock(side_effect=[failure])
    with pytest.raises(PaymentOutcomeUnknown) as exc:
        await bank.payments.execute(prepared, idempotency_key='42')
    assert exc.value.idempotency_key == '42'


async def test_default_source_is_never_a_credit_line(
    bank: TBankClient, api: respx.MockRouter
) -> None:
    api.get(host=MOBILE, path='/v1/accounts_light').respond(
        json=ok(
            [
                {'id': 'credit', 'accountType': 'Credit', 'moneyAmount': {'value': 9000}},
                {'id': 'empty', 'accountType': 'Current', 'moneyAmount': {'value': 0}},
                {'id': 'debit', 'accountType': 'Current', 'moneyAmount': {'value': 5}},
            ]
        )
    )
    assert await bank.accounts.default_source() == 'debit'
    sources = await bank.accounts.payment_sources()
    assert [(s.id, s.is_credit) for s in sources] == [('debit', False), ('credit', True)]


def test_idempotency_keys_stay_distinct_within_one_millisecond(
    bank: TBankClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr('time.time_ns', lambda: 1_700_000_000_000_000_000)
    keys = [bank.payments.new_idempotency_key() for _ in range(1000)]
    assert len(set(keys)) == len(keys)
    assert keys[0] == '1700000000000'


async def test_no_suitable_source_is_a_local_refusal(
    bank: TBankClient, api: respx.MockRouter
) -> None:
    api.get(host=MOBILE, path='/v1/accounts_light').respond(
        json=ok([{'id': 'credit', 'accountType': 'Credit', 'moneyAmount': {'value': 9000}}])
    )
    with pytest.raises(NoSourceAccount):
        await bank.accounts.default_source()


@pytest.mark.parametrize(
    'payload',
    [{'items': [{'id': '1', 'accountType': 'Current'}]}, None, ['1']],
    ids=['wrapped', 'empty', 'not-objects'],
)
async def test_reshaped_accounts_are_reported_not_treated_as_none(
    bank: TBankClient, api: respx.MockRouter, payload: Any
) -> None:
    api.get(host=MOBILE, path='/v1/accounts_light').respond(json=ok(payload))
    with pytest.raises(UnexpectedResponse) as raised:
        await bank.payments.prepare(SbpTransfer(phone='+79991234567', amount=Decimal(10)))
    assert raised.value.path == '/v1/accounts_light'


async def test_reshaped_recipient_lookup_is_not_reported_as_not_found(
    bank: TBankClient, api: respx.MockRouter
) -> None:
    api.get(host=MOBILE, path='/v1/get_requisites').respond(
        json=ok({'recipients': [{'pointerLinkId': 'secret-id'}]})
    )
    with pytest.raises(UnexpectedResponse) as raised:
        await bank.payments.resolve_recipient('+79991234567')
    assert raised.value.shape == 'recipients'
    assert 'secret-id' not in str(raised.value)
