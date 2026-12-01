import re
import time
from collections.abc import Callable, Mapping
from typing import Any, Final

from tbank_api.api.caller import ApiCaller
from tbank_api.api.payload import as_list
from tbank_api.errors import ApiError, ProviderNotFound, ValidationError
from tbank_api.models.common import JsonObject
from tbank_api.models.payments import Provider, ProviderField
from tbank_api.protocol import endpoints as ep
from tbank_api.protocol.qr import qr_hash

_CACHE_TTL_S: Final = 60.0
_GROUP_ALIASES: Final = {
    'ЖКХ': 'Коммунальные платежи',
    'Интернет, ТВ и телефония': 'Интернет ТВ и телефония',
}


class ProvidersApi:
    """Catalogue of payment providers. Available as `TBankClient.payments.providers`."""

    def __init__(self, caller: ApiCaller, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._caller = caller
        self._clock = clock
        self._cache: dict[tuple[str, str], tuple[float, Provider]] = {}

    async def groups(self) -> list[JsonObject]:
        """List provider groups, such as utilities or mobile operators."""
        data = await self._caller.get_json(ep.PROVIDER_GROUPS)
        for item in as_list(data):
            if isinstance(item.get('groups'), list):
                return as_list(item, 'groups')
        return [g for g in as_list(data, 'groups') if g.get('name') or g.get('id')]

    async def page(self, group: str = '', page: int = 1, page_size: int = 100) -> JsonObject:
        """Fetch one page of the provider catalogue.

        Args:
            group: Group name from `groups`; empty for the whole catalogue.
            page: Page number, starting at 1.
            page_size: Providers per page.
        """
        query = {'page': str(page), 'pageSize': str(page_size)}
        if group:
            query['groups'] = _GROUP_ALIASES.get(group.strip(), group.strip())
        data = await self._caller.get_json(ep.PROVIDERS_PAGE, query=query)
        if not isinstance(data, dict):
            return {}
        result: JsonObject = data.get('providersPage') or data
        return result

    async def find(self, provider_id: str, *, group: str = '', max_pages: int = 7) -> Provider:
        """Find a provider with its field schema. Results are cached for 60 seconds.

        Looks the provider up by id first, then scans the catalogue pages of `group`.

        Args:
            provider_id: Provider id.
            group: Group to scan if the lookup by id fails.
            max_pages: Maximum number of catalogue pages to scan.

        Raises:
            ProviderNotFound: The provider was not found.
        """
        key = (group, provider_id)
        if (cached := self._cache.get(key)) and self._clock() - cached[0] < _CACHE_TTL_S:
            return cached[1]
        provider = await self._by_id(provider_id)
        provider = provider or await self._scan(provider_id, group, max_pages)
        if provider is None:
            raise ProviderNotFound(f'provider {provider_id!r} not found in group {group!r}')
        self._cache[key] = (self._clock(), provider)
        return provider

    async def resolve_qr(self, qr: str) -> list[Provider]:
        """Ask the bank which providers can pay a QR, with fields prefilled from it.

        Args:
            qr: Text decoded from the QR image.
        """
        params = {'barcodeHash': qr_hash(qr), 'qr': qr, 'frontendFeatureFlag': 'SHAWithSubs'}
        data = await self._caller.get_json(ep.PAYMENT_QR_RESOLVE, query=params, body=params)
        providers = ((data or {}).get('providersList') or {}) if isinstance(data, dict) else {}
        return [Provider.model_validate(p) for p in as_list(providers, 'providers')]

    async def bank_by_bik(self, bik: str) -> JsonObject:
        """Look up a bank's name and correspondent account by its BIC.

        Args:
            bik: BIC; non-digit characters are ignored.

        Raises:
            ValidationError: `bik` does not have 9 digits.
        """
        digits = re.sub(r'\D', '', bik)
        if len(digits) != 9:
            raise ValidationError(f'BIC must have 9 digits: {bik!r}')
        data = await self._caller.get_json(ep.BANK_INFO, query={'bik': digits})
        return data if isinstance(data, dict) else {}

    async def _by_id(self, provider_id: str) -> Provider | None:
        try:
            data = await self._caller.get_json(ep.PROVIDERS_BY_IDS, query={'ids': provider_id})
        except ApiError:
            return None
        return _match(as_list(data, 'providers'), provider_id)

    async def _scan(self, provider_id: str, group: str, max_pages: int) -> Provider | None:
        for number in range(1, max(1, max_pages) + 1):
            page = await self.page(group, number)
            if found := _match(as_list(page, 'providers'), provider_id):
                return found
            if number >= int(page.get('totalPages') or 1):
                break
        return None


def _match(items: list[JsonObject], provider_id: str) -> Provider | None:
    return next(
        (Provider.model_validate(p) for p in items if str(p.get('id')) == provider_id), None
    )


def pay_fields(provider: Provider) -> list[ProviderField]:
    """List the visible fields a payment to `provider` takes, in display order.

    Args:
        provider: Result of `ProvidersApi.find`.
    """
    fields = []
    for field in provider.fields:
        usage = next(
            (u for u in field.get('usageTypes') or [] if _usage_code(u) == 'Pay'),
            None,
        )
        if usage is None or not usage.get('visible', True):
            continue
        fields.append(
            ProviderField(
                id=str(field.get('id') or ''),
                name=str(field.get('name') or ''),
                regexp=str(field.get('regexp') or ''),
                hint=str(field.get('hint') or ''),
                type=str(field.get('type') or field.get('fieldType') or ''),
                required=bool(usage.get('required')),
                editable=bool(usage.get('editable', True)),
                order=int(usage.get('order', usage.get('orderId', 0)) or 0),
                default_value=str(field.get('defaultValue') or ''),
            )
        )
    return sorted(fields, key=lambda f: (f.order, f.id))


def validate_fields(provider: Provider, values: Mapping[str, str]) -> list[str]:
    """Check payment fields against the provider's schema.

    Args:
        provider: Result of `ProvidersApi.find`.
        values: Field values, keyed by `ProviderField.id`.

    Returns:
        Human-readable problems; empty if the fields are valid.
    """
    schema = pay_fields(provider)
    known = {f.id for f in schema}
    problems = []
    for field in schema:
        value = values.get(field.id)
        if not value:
            if field.required:
                problems.append(f'missing required field {field.id} ({field.name})')
            continue
        if field.regexp:
            try:
                matches = re.fullmatch(field.regexp, value) is not None
            except re.error:
                problems.append(f'{field.id}: provider regexp is not parseable; check manually')
                continue
            if not matches:
                hint = f' — {field.hint}' if field.hint else ''
                problems.append(f'{field.id} ({field.name}) does not match {field.regexp}{hint}')
    problems.extend(
        f'field {name!r} is not accepted; allowed: {", ".join(sorted(known))}'
        for name in values
        if name not in known
    )
    return problems


def _usage_code(usage: Any) -> str | None:
    if not isinstance(usage, dict):
        return None
    code = usage.get('code') or usage.get('usageTypeCode')
    return str(code) if code else None
