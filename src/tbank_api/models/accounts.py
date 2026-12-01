from enum import StrEnum

from tbank_api.models.common import BankModel, Currency, Money


class AccountType(StrEnum):
    CURRENT = 'Current'
    CREDIT = 'Credit'
    SAVING = 'Saving'
    DEPOSIT = 'Deposit'
    EXTERNAL = 'ExternalAccount'


class Card(BankModel):
    id: str
    ucid: str | None = None
    name: str = ''
    status: str = ''
    payment_system: str = ''
    card_number: str = ''
    is_virtual: bool = False


class Account(BankModel):
    id: str
    name: str = ''
    account_type: str = ''
    status: str = ''
    currency: Currency | None = None
    money_amount: Money | None = None
    credit_limit: Money | None = None
    debt_amount: Money | None = None
    cards: tuple[Card, ...] = ()
    card: Card | None = None

    @property
    def all_cards(self) -> tuple[Card, ...]:
        return self.cards or ((self.card,) if self.card else ())

    @property
    def is_rub(self) -> bool:
        name = (self.currency.name if self.currency else 'RUB').upper()
        return name in {'RUB', 'RUBLES', 'РОССИЙСКИЙ РУБЛЬ', '₽'}

    @property
    def balance(self) -> Money | None:
        return self.money_amount
