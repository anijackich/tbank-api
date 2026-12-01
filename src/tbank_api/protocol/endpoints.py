from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Literal, TypedDict, Unpack

from tbank_api.protocol.constants import (
    CLIENT_ID,
    COMMON_GW,
    DOCUMENTS_API,
    ID_API,
    INVEST_API,
    INVEST_GW,
    MOBILE_API,
    NATIVE_ACCEPT,
    SHORTCUTS_API,
)


class Context(StrEnum):
    NATIVE = 'native'
    BARE = 'bare'


class BodyKind(StrEnum):
    NONE = 'none'
    JSON = 'json'
    FORM = 'form'


class ResponseKind(StrEnum):
    JSON = 'json'
    BYTES = 'bytes'


@dataclass(frozen=True, slots=True)
class Endpoint:
    method: Literal['GET', 'POST']
    host: str
    path: str
    params: Mapping[str, str] = field(default_factory=dict)
    headers: Mapping[str, str] = field(default_factory=dict)
    context: Context = Context.NATIVE
    body: BodyKind = BodyKind.NONE
    response: ResponseKind = ResponseKind.JSON
    client_level: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, 'params', MappingProxyType(dict(self.params)))
        object.__setattr__(self, 'headers', MappingProxyType(dict(self.headers)))


class _Options(TypedDict, total=False):
    params: Mapping[str, str]
    headers: Mapping[str, str]
    context: Context
    body: BodyKind
    response: ResponseKind
    client_level: bool


def _get(path: str, host: str = MOBILE_API, **options: Unpack[_Options]) -> Endpoint:
    return Endpoint('GET', host, path, **options)


def _post(path: str, host: str = MOBILE_API, **options: Unpack[_Options]) -> Endpoint:
    return Endpoint('POST', host, path, **options)


PING = _post('/v1/ping')
USER_INFO = _get(
    '/userinfo/userinfo',
    ID_API,
    params={'ccc': 'true', 'cpswc': 'true', 'client_id': CLIENT_ID},
    headers={'Accept': '*/*'},
    context=Context.BARE,
)

ACCOUNTS = _get('/v1/accounts_light')
ACCOUNT_REQUISITES = _get('/v1/account_group_requisites')
ACCOUNT_DETAILS = _get('/v1/account_details')
OPERATIONS = _get('/v1/operations')
OPERATIONS_HISTOGRAM = _get(
    '/v1/operations_histogram',
    params={
        'period': 'day',
        'config': 'allNotInner',
        'groupBy': 'category',
        'timeZone': '+03:00',
    },
)
STATEMENTS = _get('/v1/statements')
STATEMENT_EXIST = _get('/v1/statement_exist')
FULL_DEBT_AMOUNT = _get('/v1/full_debt_amount')

CARD_LIMITS = _get('/v1/limits')
CARD_CREDENTIALS = _get('/v1/card_credentials', client_level=True)
AVAILABLE_CARDS = _get('/v1/available_cards')

ACTIVE_LOANS = _get('/v1/active_loans')
CREDIT_PAYMENT_SCHEDULE = _get('/v1/credit/payment_schedule')
CREDIT_RATING = _get('/v1/credit_rating')
SUBSCRIPTIONS = _get('/v1/subscription/all', client_level=True)
SUBSCRIPTION_BILLS = _get('/v1/subscription/all_bills', client_level=True)
MERCHANT_SUBSCRIPTIONS = _get('/subscriptions/merchant/v2/subscriptions')
INVOICES_TO_PAY = _get('/v1/cm/invoices_to_pay', client_level=True)
PAYMENT_TEMPLATES = _get('/v1/templates', client_level=True)
AUTOPAYMENTS = _get('/v1/autopayments', client_level=True)
PAYMENT_SHORTCUTS = _get('/v2/shortcuts', SHORTCUTS_API)
SBP_SUBSCRIPTIONS = _get('/v1/sbp/subscription/list', client_level=True)
SBP_ME2ME = _get('/v1/get_sbp_cache', params={'me2meOnly': 'true'})
CONTACTS = _post('/v1/contact/list')
CLIENT_OFFERS = _get('/v1/client_offer_essences', client_level=True)
SERVICES = _get('/v1/services')
BUNDLES = _get('/bundles/api/v1/allBundles', COMMON_GW)
MANAGER_INFO = _get('/v1/manager_info', client_level=True)
SHARED_RESOURCES = _get('/v1/list_shared_resources')
SHARED_RESOURCES_OWNED = _get('/v1/list_owner_shared_resources')
BUSINESS_ACCOUNT_INFO = _get('/v1/get_business_account_info')
GIFTS = _get('/v1/gift/for_recipient')
APPOINTMENTS = _get('/appointment/v1/deliveries/active')

FINHEALTH_PRESETS = _get('/finhealth/v2/settings/accounts/presets/default')
FINHEALTH_BALANCE_TOTAL = _get('/finhealth/v2/metric/balance/total')
FINHEALTH_BALANCE_TURNOVER = _get('/finhealth/v2/metric/balance/turnover')
FINHEALTH_INVEST_TURNOVER = _get('/finhealth/v2/metric/invest/turnover')

INVESTBOX_ACCOUNTS = _get('/investbox/api/account/all', INVEST_API)
INVESTBOX_YIELD = _get('/investbox/api/product/yield', INVEST_API)
INVESTBOX_OFFERS = _get('/investbox/deposit/api/investdeposit/offers/info', INVEST_GW)
BROKER_MARGIN = _get('/broker-api/portfolio/margin-attributes', INVEST_API)
PENSION_PROFILE = _get('/pension/person/api/v2/client/profile', INVEST_GW)
PORTFOLIO_STATISTICS = _get('/ca-portfolio/api/v1/user/portfolio/statistics', INVEST_GW)
INVEST_OPERATIONS = _get('/ca-operations/api/v1/user/operations', INVEST_GW)
PURCHASED_SECURITIES = _get('/invest-portfolio/portfolios/purchased-securities', INVEST_GW)

BANK_DOCUMENTS = _get(
    '/v3/cx-evolution-api/documents/get-document-list',
    DOCUMENTS_API,
    headers={'X-Api-Version': 'v2'},
)
PAYMENT_RECEIPT_PDF = _get(
    '/v1/payment_receipt_pdf',
    headers={'Accept': NATIVE_ACCEPT},
    response=ResponseKind.BYTES,
)

RECIPIENT_REQUISITES = _get('/v1/get_requisites', client_level=True)
BANK_INFO = _get('/v1/bank_info')
PROVIDER_GROUPS = _get('/providers/providers/groups/filter')
PROVIDERS_BY_IDS = _get('/providers/compatible/filter')
PROVIDERS_PAGE = _get('/providers/compatible/page', params={'frontendFeatureFlag': 'SHAWithSubs'})
PAYMENT_QR_RESOLVE = _post('/providers/providers/qr/resolve', body=BodyKind.JSON)
PAYMENT_COMMISSION = _post('/v1/payment_commission', body=BodyKind.FORM)
PAY = _post('/v1/pay', body=BodyKind.FORM)
CONFIRM = _post('/v1/confirm', body=BodyKind.FORM)
