import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from tbank_api.errors import InvalidAmount, InvalidPhone

_KOPECK = Decimal('0.01')


def normalize_amount(value: Decimal | int | str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise InvalidAmount(f'not a number: {value!r}') from None
    if not amount.is_finite() or amount <= 0:
        raise InvalidAmount(f'amount must be positive and finite: {value!r}')
    return amount.quantize(_KOPECK, rounding=ROUND_HALF_UP)


def wire_amount(amount: Decimal) -> int | float:
    amount = normalize_amount(amount)
    return int(amount) if amount == amount.to_integral_value() else float(amount)


def normalize_phone(phone: str) -> str:
    digits = re.sub(r'\D', '', phone)
    if len(digits) == 11 and digits.startswith('8'):
        digits = f'7{digits[1:]}'
    elif len(digits) == 10 and digits.startswith('9'):
        digits = f'7{digits}'
    if len(digits) != 11 or not digits.startswith('7'):
        raise InvalidPhone(f'not a Russian mobile number: {phone!r}')
    return f'+{digits}'
