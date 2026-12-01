from enum import StrEnum

from tbank_api.models.common import BankModel, Currency, Money


class AccountType(StrEnum):
    """Known values of `Account.account_type`."""

    CURRENT = 'Current'
    CREDIT = 'Credit'
    SAVING = 'Saving'
    DEPOSIT = 'Deposit'
    EXTERNAL = 'ExternalAccount'


class Card(BankModel):
    """A card attached to an account.

    Attributes:
        ucid: Card id used by `CardsApi`.
        card_number: Masked card number.
    """

    id: str
    ucid: str | None = None
    name: str = ''
    status: str = ''
    payment_system: str = ''
    card_number: str = ''
    is_virtual: bool = False


class Account(BankModel):
    """A bank account. Fields not listed here stay available as extra attributes.

    Attributes:
        account_type: One of `AccountType`, or another value the bank returns.
        money_amount: Current balance; also available as `balance`.
    """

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
        """Cards attached to the account, whichever field the bank used."""
        return self.cards or ((self.card,) if self.card else ())

    @property
    def is_rub(self) -> bool:
        """Whether the account is in rubles."""
        name = (self.currency.name if self.currency else 'RUB').upper()
        return name in {'RUB', 'RUBLES', 'РОССИЙСКИЙ РУБЛЬ', '₽'}

    @property
    def balance(self) -> Money | None:
        """Current balance."""
        return self.money_amount
