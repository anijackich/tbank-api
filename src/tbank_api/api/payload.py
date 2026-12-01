from typing import Any

from tbank_api.models.common import JsonObject


def as_list(data: Any, *keys: str) -> list[JsonObject]:
    if isinstance(data, dict):
        data = next((data[key] for key in keys if isinstance(data.get(key), list)), [])
    return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []
