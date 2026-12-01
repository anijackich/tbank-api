from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from tbank_api.models.common import BankModel, BankTime, Money, Period, ResultModel


class OperationType(StrEnum):
    DEBIT = 'Debit'
    CREDIT = 'Credit'


class Category(BankModel):
    id: str = ''
    name: str = ''


class Operation(BankModel):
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
        return self.type == OperationType.DEBIT

    @property
    def time(self) -> datetime | None:
        return self.operation_time or self.debiting_time


class CategorySpending(ResultModel):
    category: str
    amount: Decimal
    share_percent: Decimal


class SpendingReport(ResultModel):
    period: Period
    currency: str
    total_spent: Decimal
    total_earned: Decimal
    categories: tuple[CategorySpending, ...]
