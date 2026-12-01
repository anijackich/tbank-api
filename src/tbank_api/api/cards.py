from typing import Any

from tbank_api.api.caller import ApiCaller
from tbank_api.api.payload import as_list
from tbank_api.models.common import JsonObject
from tbank_api.protocol import endpoints as ep
from tbank_api.protocol.constants import IOS_VERSION, PLATFORM
from tbank_api.protocol.device import DeviceProfile


class CardsApi:
    """Card limits and credentials. Available as `TBankClient.cards`.

    Cards themselves are listed in `Account.all_cards`; methods here take a card's `ucid`.
    """

    def __init__(self, caller: ApiCaller, device: DeviceProfile) -> None:
        self._caller = caller
        self._device = device

    async def limits(self, ucid: str) -> list[JsonObject]:
        """List spending limits of a card and how much of each is used.

        Args:
            ucid: Card id, see `Card.ucid`.
        """
        return as_list(await self._caller.get_json(ep.CARD_LIMITS, query={'ucid': ucid}))

    async def credentials(self, ucid: str) -> JsonObject:
        """Reveal the full card number, CVV and expiry date.

        The result is highly sensitive: never log or persist it.

        Args:
            ucid: Card id, see `Card.ucid`.
        """
        query = {
            'ucid': ucid,
            'fingerprint': self._device.credentials_fingerprint(),
            'fingerprint_change_date': '0',
            'mobile_device_os': PLATFORM,
            'mobile_device_os_version': IOS_VERSION,
            'mobile_device_model': self._device.model,
        }
        data = await self._caller.get_json(ep.CARD_CREDENTIALS, query=query)
        return data if isinstance(data, dict) else {}

    async def available(self) -> Any:
        """List card products the user can order."""
        return await self._caller.get_json(ep.AVAILABLE_CARDS)
