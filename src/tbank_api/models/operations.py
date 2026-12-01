from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from tbank_api.models.common import BankModel, BankTime, Money, Period, ResultModel


class OperationType(StrEnum):
    """Direction of an operation: money out (`DEBIT`) or in (`CREDIT`)."""

    DEBIT = 'Debit'
    CREDIT = 'Credit'


class Category(BankModel):
    """Spending category assigned by the bank."""

    id: str = ''
    name: str = ''


class Operation(BankModel):
    """A single operation. Fields not listed here stay available as extra attributes.

    Attributes:
        account: Id of the account the operation belongs to.
        type: One of `OperationType`.
        amount: Amount; its direction is given by `type`.
    """

    id: str
    account: str = ''
    type: str = ''
    status: str = ''
    amount: Money
    description: str = ''
    operation_time: BankTime | None = None
    debiting_time: BankTime | None = None
    category: Category | None = None

    @property
    def is_debit(self) -> bool:
        """Whether money left the account."""
        return self.type == OperationType.DEBIT

    @property
    def time(self) -> datetime | None:
        """When the operation happened, falling back to when it was debited."""
        return self.operation_time or self.debiting_time


class CategorySpending(ResultModel):
    """Spending in one category.

    Attributes:
        share_percent: Share of the total spending, in percent.
    """

    category: str
    amount: Decimal
    share_percent: Decimal


class SpendingReport(ResultModel):
    """Spending and income over a period, from `AnalyticsApi.spending`.

    Attributes:
        categories: Spending by category, largest first.
    """

    period: Period
    currency: str
    total_spent: Decimal
    total_earned: Decimal
    categories: tuple[CategorySpending, ...]
