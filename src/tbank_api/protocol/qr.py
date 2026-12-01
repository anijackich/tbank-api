import hashlib
from decimal import Decimal
from typing import Final

from tbank_api.errors import InvalidPaymentQr
from tbank_api.models.payments import PaymentQr

_PREFIX: Final = 'ST0001'
_TO_PROVIDER_FIELD: Final = {
    'name': 'addressee',
    'personalacc': 'bankAcnt',
    'bankname': 'bankName',
    'bic': 'bankBik',
    'correspacc': 'bankCorrAcnt',
    'payeeinn': 'inn',
    'kpp': 'kpp',
    'purpose': 'comment',
    'persacc': 'account',
}


def qr_hash(qr: str) -> str:
    return hashlib.sha1(qr.encode()).hexdigest()


def parse_payment_qr(qr: str) -> PaymentQr:
    text = qr.strip()
    if not text.upper().startswith(_PREFIX):
        raise InvalidPaymentQr(f'not a GOST R 56042-2014 payment QR (must start with {_PREFIX})')
    head, _, rest = text.partition('|')
    fields = {
        key.strip(): value
        for key, sep, value in (chunk.partition('=') for chunk in rest.split('|'))
        if sep and key.strip()
    }
    requisites = {
        target: value.strip()
        for key, value in fields.items()
        if (target := _TO_PROVIDER_FIELD.get(key.lower())) and value.strip()
    }
    raw_sum = next((v for k, v in fields.items() if k.lower() == 'sum'), '').strip()
    amount = Decimal(raw_sum) / 100 if raw_sum.isdecimal() else None
    return PaymentQr(
        format=head, fields=fields, requisites=requisites, amount=amount, hash=qr_hash(text)
    )
