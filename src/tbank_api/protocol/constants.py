from typing import Final

APP_VERSION: Final = '7.31.6'
IOS_VERSION: Final = '26.5.2'

MOBILE_API: Final = 'https://api.t-bank-app.ru'
ID_API: Final = 'https://id.t-bank-app.ru'
INVEST_API: Final = 'https://api-invest.t-bank-app.ru'
INVEST_GW: Final = 'https://api-invest-gw.t-bank-app.ru'
COMMON_GW: Final = 'https://api-common-gw.t-bank-app.ru'
DOCUMENTS_API: Final = 'https://cx-evolution-api.t-bank-app.ru'
SHORTCUTS_API: Final = 'https://shortcuts.t-bank-app.ru'

CLIENT_ID: Final = 'gorod-app'
CLIENT_VERSION: Final = '112.0.0'
APP_NAME: Final = 'mobile'
PLATFORM: Final = 'ios'
VENDOR: Final = 't_ios'
ORIGIN: Final = 'mobile,ib5,loyalty,platform'
CONNECTION_TYPE: Final = 'WiFi'
OAUTH_USER_AGENT: Final = 'okhttp/4.12.0'

BASE_QUERY: Final = {
    'appName': APP_NAME,
    'appVersion': APP_VERSION,
    'origin': ORIGIN,
    'platform': PLATFORM,
    'ccc': 'true',
    'cpswc': 'true',
    'connectionType': CONNECTION_TYPE,
    'inache': 'drivetransitt',
}

JSON_ACCEPT: Final = 'application/json'
NATIVE_ACCEPT: Final = 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'

STRICT_XAPP_HOSTS: Final = frozenset(
    {
        'social-api.t-bank-app.ru',
        'api-invest-gw.t-bank-app.ru',
        'myauto.t-bank-app.ru',
        'polls.tbank.ru',
        'cx-evolution-api.t-bank-app.ru',
    }
)

WIDE_COOKIES: Final = ('__P__wuid', 'api_sso_id', 'sso_used')

SBP_PHONE_POINTER_TYPE: Final = '8276'
TBANK_INNER_WORKFLOW: Final = 'TinkoffInner'
