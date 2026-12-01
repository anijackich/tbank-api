from typing import Any

from tbank_api.errors import UnexpectedResponse
from tbank_api.models.common import JsonObject
from tbank_api.protocol.endpoints import Endpoint
from tbank_api.protocol.envelope import payload_shape


def as_list(data: Any, *keys: str) -> list[JsonObject]:
    if isinstance(data, dict):
        data = next((data[key] for key in keys if isinstance(data.get(key), list)), [])
    return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []


def require_list(data: Any, endpoint: Endpoint, *keys: str) -> list[JsonObject]:
    items = data
    if isinstance(data, dict):
        items = next((data[key] for key in keys if isinstance(data.get(key), list)), data)
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise UnexpectedResponse(endpoint.path, payload_shape(data))
    return items
