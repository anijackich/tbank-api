from datetime import UTC, datetime
from decimal import Decimal

import pytest

from tbank_api import Account, InvalidPaymentQr, Operation, Period, Provider
from tbank_api.api.analytics import summarize_histogram
from tbank_api.api.payments.providers import pay_fields, validate_fields
from tbank_api.api.payments.recipients import parse_recipients, pick_recipient
from tbank_api.errors import AmbiguousRecipient, RecipientNotFound
from tbank_api.protocol.qr import parse_payment_qr, qr_hash
from tests.conftest import fixture

PERIOD = Period(datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 31, tzinfo=UTC))


class TestQr:
    def test_invoice_qr_becomes_transfer_legal_requisites(self) -> None:
        capture = fixture('transfer_legal')
        qr = parse_payment_qr(capture['qr'])
        assert qr.format == capture['qr_format']
        assert qr.amount == Decimal('1234.56')
        assert qr.requisites == capture['provider_defaults']
        assert qr.hash == qr_hash(capture['qr'])

    def test_rejects_non_payment_qr(self) -> None:
        with pytest.raises(InvalidPaymentQr):
            parse_payment_qr('https://example.com')


class TestProviders:
    @pytest.mark.parametrize('source', ['provider_catalogue', 'provider_resolved'])
    def test_both_schema_spellings_yield_the_same_fields(self, source: str) -> None:
        provider = Provider.model_validate(fixture('transfer_legal')[source])
        fields = {f.id: f for f in pay_fields(provider)}
        assert {'bankAcnt', 'bankBik', 'inn', 'addressee', 'nds'} <= set(fields)
        assert fields['addressee'].required

    def test_captured_requisites_are_valid(self) -> None:
        capture = fixture('transfer_legal')
        provider = Provider.model_validate(capture['provider_catalogue'])
        values = capture['commission_request']['providerFields']
        assert validate_fields(provider, values) == []

    def test_problems_are_reported_per_field(self) -> None:
        capture = fixture('transfer_legal')
        provider = Provider.model_validate(capture['provider_catalogue'])
        values = dict(capture['commission_request']['providerFields'])
        values['bankBik'] = '12'
        del values['inn']
        values['surprise'] = 'x'
        problems = validate_fields(provider, values)
        assert any(p.startswith('bankBik') for p in problems)
        assert any('inn' in p and 'missing' in p for p in problems)
        assert any('surprise' in p for p in problems)


class TestRecipients:
    def test_tbank_account_has_no_sbp_member(self) -> None:
        capture = fixture('recipient')
        recipients = parse_recipients(capture['internal']['payload'], capture['phone'])
        assert len(recipients) == 1
        assert recipients[0].is_tbank
        assert recipients[0].bank_member_id is None
        assert recipients[0].masked_name == capture['masked_fio']

    def test_sbp_banks_carry_member_ids(self) -> None:
        capture = fixture('recipient')
        recipients = parse_recipients(capture['external']['payload'], capture['phone'])
        assert recipients
        assert all(r.bank_member_id and not r.is_tbank for r in recipients)

    def test_several_without_default_is_never_guessed(self) -> None:
        capture = fixture('recipient')
        candidates = parse_recipients(
            capture['internal']['payload'] + capture['external']['payload'], capture['phone']
        )
        if any(c.is_default_bank for c in candidates):
            pytest.skip('fixture marks a default bank')
        with pytest.raises(AmbiguousRecipient) as exc:
            pick_recipient(capture['phone'], candidates)
        assert exc.value.candidates == tuple(candidates)

    def test_nobody(self) -> None:
        with pytest.raises(RecipientNotFound):
            pick_recipient('+79990000000', [])


def test_histogram_tree_is_summed_by_category() -> None:
    def side(total: float, *entries: tuple[str, float]) -> dict[str, object]:
        return {
            'summary': {'value': total, 'currency': {'name': 'RUB'}},
            'intervals': [
                {'aggregated': [{'category': {'name': n}, 'amount': {'value': v}}]}
                for n, v in entries
            ],
        }

    report = summarize_histogram(
        {
            'spending': side(-300.0, ('Food', -200.0), ('Taxi', -50.0), ('Food', -50.0)),
            'earning': side(1000.0, ('Salary', 1000.0)),
        },
        PERIOD,
    )
    assert report.total_spent == Decimal('300.00')
    assert report.total_earned == Decimal('1000.00')
    assert [(c.category, c.amount) for c in report.categories] == [
        ('Food', Decimal('250.00')),
        ('Taxi', Decimal('50.00')),
    ]
    assert report.categories[0].share_percent == Decimal('83.33')


def test_account_model_reads_bank_payload() -> None:
    account = Account.model_validate(
        {
            'id': 5001,
            'name': 'Black',
            'accountType': 'Current',
            'currency': {'name': 'RUB', 'code': 643},
            'moneyAmount': {'value': 10.5, 'currency': {'name': 'RUB'}},
            'cards': [{'id': 1, 'ucid': 77, 'paymentSystem': 'MIR'}],
            'somethingNew': True,
        }
    )
    assert account.id == '5001'
    assert account.balance is not None and account.balance.value == Decimal('10.5')
    assert account.all_cards[0].ucid == '77'
    assert account.is_rub


def test_operation_time_is_read_from_milliseconds() -> None:
    operation = Operation.model_validate(
        {
            'id': 'op',
            'type': 'Debit',
            'amount': {'value': 1, 'currency': {'name': 'RUB'}},
            'operationTime': {'milliseconds': 1_767_225_600_000},
        }
    )
    assert operation.is_debit
    assert operation.time == datetime(2026, 1, 1, tzinfo=UTC)
