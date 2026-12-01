from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from tbank_api.api.caller import ApiCaller
from tbank_api.models.common import JsonObject, Period
from tbank_api.models.operations import CategorySpending, SpendingReport
from tbank_api.protocol import endpoints as ep

_CENT = Decimal('0.01')


class AnalyticsApi:
    """Spending and income analytics. Available as `TBankClient.analytics`."""

    def __init__(self, caller: ApiCaller) -> None:
        self._caller = caller

    async def histogram(
        self,
        period: Period,
        *,
        account_id: str | None = None,
        interval: str = 'day',
        group_by: str = 'category',
    ) -> JsonObject:
        """Fetch the bank's raw spending and earning histogram.

        Args:
            period: Time range to aggregate.
            account_id: Limit the histogram to one account.
            interval: Bucket size, sent to the bank as `period`.
            group_by: Aggregation key, sent to the bank as `groupBy`.
        """
        query = {
            'start': str(period.start_ms),
            'end': str(period.end_ms),
            'period': interval,
            'groupBy': group_by,
        }
        if account_id:
            query['accounts'] = account_id
        result: JsonObject = await self._caller.get_json(ep.OPERATIONS_HISTOGRAM, query=query)
        return result

    async def spending(self, period: Period, *, account_id: str | None = None) -> SpendingReport:
        """Summarize spending and income by category for a period.

        Args:
            period: Time range to summarize.
            account_id: Limit the report to one account.
        """
        return summarize_histogram(await self.histogram(period, account_id=account_id), period)


def summarize_histogram(payload: JsonObject, period: Period) -> SpendingReport:
    """Build a `SpendingReport` from a raw `AnalyticsApi.histogram` payload.

    Amounts are rounded half-up to kopecks; categories are sorted by amount, largest first.

    Args:
        payload: Raw histogram.
        period: Period the histogram covers, copied into the report.
    """
    spent, by_category = _histogram_side(payload.get('spending'))
    earned, _ = _histogram_side(payload.get('earning'))
    currency = (((payload.get('spending') or {}).get('summary') or {}).get('currency') or {}).get(
        'name'
    ) or 'RUB'
    categories = sorted(
        (
            CategorySpending(
                category=name,
                amount=amount.quantize(_CENT, ROUND_HALF_UP),
                share_percent=(amount / spent * 100).quantize(_CENT, ROUND_HALF_UP)
                if spent
                else Decimal(0),
            )
            for name, amount in by_category.items()
        ),
        key=lambda item: item.amount,
        reverse=True,
    )
    return SpendingReport(
        period=period,
        currency=currency,
        total_spent=spent.quantize(_CENT, ROUND_HALF_UP),
        total_earned=earned.quantize(_CENT, ROUND_HALF_UP),
        categories=tuple(categories),
    )


def _histogram_side(side: Any) -> tuple[Decimal, dict[str, Decimal]]:
    if not isinstance(side, dict):
        return Decimal(0), {}
    by_category: dict[str, Decimal] = {}
    for interval in side.get('intervals') or []:
        for entry in (interval or {}).get('aggregated') or []:
            if not isinstance(entry, dict):
                continue
            name = str(
                (entry.get('category') or {}).get('name')
                or entry.get('groupBy')
                or entry.get('groupByKey')
                or '?'
            )
            amount = entry.get('amount')
            value = _decimal(amount.get('value') if isinstance(amount, dict) else amount)
            if value is not None:
                by_category[name] = by_category.get(name, Decimal(0)) + abs(value)
    total = _decimal((side.get('summary') or {}).get('value'))
    if total is None:
        return sum(by_category.values(), Decimal(0)), by_category
    return abs(total), by_category


def _decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, int | float | str | Decimal):
        return None
    try:
        result = Decimal(str(value))
    except ArithmeticError:
        return None
    return result if result.is_finite() else None
