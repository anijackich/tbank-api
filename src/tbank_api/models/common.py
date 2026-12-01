from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, model_validator
from pydantic.alias_generators import to_camel

type JsonObject = dict[str, Any]


class BankModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_alias=True,
        validate_by_name=True,
        extra='allow',
        frozen=True,
        coerce_numbers_to_str=True,
    )


class ResultModel(BaseModel):
    model_config = ConfigDict(frozen=True)


class Currency(BankModel):
    name: str = 'RUB'
    code: int | None = None
    str_code: str | None = None

    @model_validator(mode='before')
    @classmethod
    def _from_name(cls, value: Any) -> Any:
        return {'name': value} if isinstance(value, str) else value


class Money(BankModel):
    value: Decimal
    currency: Currency = Currency()

    @model_validator(mode='before')
    @classmethod
    def _from_number(cls, value: Any) -> Any:
        return {'value': value} if isinstance(value, int | float | str | Decimal) else value


def _from_bank_time(value: Any) -> Any:
    if isinstance(value, dict):
        value = value.get('milliseconds')
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value / 1000, UTC)
    return value


type BankTime = Annotated[datetime, BeforeValidator(_from_bank_time)]


@dataclass(frozen=True, slots=True)
class Period:
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError('Period bounds must be timezone-aware')
        if self.start > self.end:
            raise ValueError('Period start is after its end')

    @classmethod
    def last_days(cls, days: int, *, now: datetime | None = None) -> Period:
        end = now or datetime.now(UTC)
        return cls(end - timedelta(days=days), end)

    @property
    def start_ms(self) -> int:
        return int(self.start.timestamp() * 1000)

    @property
    def end_ms(self) -> int:
        return int(self.end.timestamp() * 1000)
