from collections.abc import Sequence
from typing import Final

from tbank_api.api.caller import ApiCaller
from tbank_api.api.payload import as_list
from tbank_api.errors import AmbiguousRecipient, RecipientNotFound
from tbank_api.models.common import JsonObject
from tbank_api.models.payments import Recipient
from tbank_api.protocol import endpoints as ep
from tbank_api.protocol.constants import TBANK_INNER_WORKFLOW
from tbank_api.protocol.formats import normalize_phone

_EXTERNAL_QUERY: Final = {'withTinkoff': 'true', 'gapBanks': 'true'}


class RecipientsApi:
    def __init__(self, caller: ApiCaller) -> None:
        self._caller = caller

    async def resolve(self, phone: str) -> list[Recipient]:
        pointer = normalize_phone(phone)
        internal = await self._lookup(pointer, 'internal')
        external = await self._lookup(pointer, 'external')
        return internal + external

    async def _lookup(self, pointer: str, source: str) -> list[Recipient]:
        query = {
            'pointerType': 'phone',
            'pointer': pointer,
            'pointerSource': source,
            **(_EXTERNAL_QUERY if source == 'external' else {}),
        }
        items = as_list(await self._caller.get_json(ep.RECIPIENT_REQUISITES, query=query))
        return parse_recipients(items, pointer)


def parse_recipients(items: Sequence[JsonObject], phone: str) -> list[Recipient]:
    recipients = []
    for item in items:
        display = {
            field.get('name'): field.get('value')
            for field in item.get('displayFields') or []
            if isinstance(field, dict)
        }
        brand = item.get('brand') or {}
        workflow = str(item.get('workflowType') or '')
        member_id = display.get('bankMemberId')
        recipients.append(
            Recipient(
                phone=phone,
                masked_name=str(display.get('maskedFIO') or ''),
                bank_name=str(brand.get('name') or ''),
                bank_id=str(brand.get('id') or ''),
                bank_member_id=str(member_id) if member_id else None,
                pointer_link_id=str(item.get('pointerLinkId') or ''),
                workflow_type=workflow,
                is_default_bank=bool(item.get('isDefaultBank')),
                is_tbank=workflow == TBANK_INNER_WORKFLOW,
            )
        )
    return recipients


def pick_recipient(phone: str, candidates: Sequence[Recipient]) -> Recipient:
    if not candidates:
        raise RecipientNotFound(f'{phone} is neither a T-Bank client nor registered in SBP')
    if default := next((c for c in candidates if c.is_default_bank), None):
        return default
    if len(candidates) == 1:
        return candidates[0]
    raise AmbiguousRecipient(phone, candidates)
