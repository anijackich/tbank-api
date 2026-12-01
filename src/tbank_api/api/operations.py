from tbank_api.api.caller import ApiCaller
from tbank_api.api.payload import as_list
from tbank_api.models.common import Period
from tbank_api.models.operations import Operation
from tbank_api.protocol import endpoints as ep


class OperationsApi:
    """Operation history. Available as `TBankClient.operations`."""

    def __init__(self, caller: ApiCaller) -> None:
        self._caller = caller

    async def history(self, period: Period, *, account_id: str | None = None) -> list[Operation]:
        """List operations within a period.

        Args:
            period: Time range to fetch.
            account_id: Keep only operations of this account.
        """
        query = {'start': str(period.start_ms), 'end': str(period.end_ms)}
        items = as_list(await self._caller.get_json(ep.OPERATIONS, query=query))
        operations = [Operation.model_validate(item) for item in items]
        if account_id is not None:
            operations = [op for op in operations if op.account == account_id]
        return operations
