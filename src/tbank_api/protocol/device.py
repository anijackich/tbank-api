import json
import uuid
from typing import Final

from pydantic import BaseModel, ConfigDict

from tbank_api.protocol.constants import APP_VERSION, IOS_VERSION

_PAY_CONSTANTS: Final = {
    'colorDepth': '24',
    'debug': '0',
    'emulator': '0',
    'jailbreak': 'false',
    'javaEnabled': 'false',
    'javaScriptEnabled': 'true',
    'notificationUrl': 'https://api.t-bank-app.ru/v1/3ds',
}


class DeviceProfile(BaseModel):
    """The phone the client presents itself as to the bank's anti-fraud checks.

    Attributes:
        timezone_offset_minutes: UTC offset, e.g. 180 for Moscow.
        model: Apple model identifier, e.g. `iPhone18,4`.
        latitude: Reported with payment confirmations.
        longitude: Reported with payment confirmations.
    """

    model_config = ConfigDict(frozen=True)

    screen_width: int = 1260
    screen_height: int = 2736
    language: str = 'ru-CY'
    timezone_offset_minutes: int = 180
    model: str = 'iPhone18,4'
    latitude: str = '55.751244'
    longitude: str = '37.618423'

    def pay_block(self) -> dict[str, str]:
        """Return the device fields sent with every payment."""
        return {
            **_PAY_CONSTANTS,
            'device_screen_height': str(self.screen_height),
            'device_screen_width': str(self.screen_width),
            'language': self.language,
            'timezone': str(self.timezone_offset_minutes),
        }

    def credentials_fingerprint(self) -> str:
        """Return the fingerprint sent when revealing card credentials."""
        tz = str(self.timezone_offset_minutes).lstrip('+-')
        return (
            f'{mobile_user_agent()}###{self.screen_width}x{self.screen_height}x32'
            f'###-{tz}###false###false###'
        )


def mobile_user_agent() -> str:
    major, minor, patch = (int(part) for part in APP_VERSION.split('.'))
    build = major * 1_000_000 + minor * 10_000 + patch * 1_000
    return f'iPhone/iOS({IOS_VERSION})/TCSMB/{APP_VERSION}({build})'


def new_device_id() -> str:
    return str(uuid.uuid4()).upper()


def auth_fingerprint(device_id: str) -> str:
    blob = {
        'identifierForVendor': device_id,
        'tDeviceId': device_id,
        'mobileDeviceOs': 'iOS',
        'systemVersion': '17.5.1',
        'appVersion': APP_VERSION,
        'bundleId': 'com.idamob.tinkoff.android',
        'timeZoneName': 'Europe/Moscow',
        'language': 'ru',
        'root_flag': 'false',
        'jailbreak': 'false',
        'emulator': 0,
        'debug': 0,
        'lockedDevice': 1,
        'autologinUsed': False,
        'screenWidth': 390,
        'screenHeight': 844,
        'screenResolution': '1170*2532',
        'screenDpi': 3,
        'systemFontSize': 17,
        'labelFontSize': 17,
        'frontCameraAvailable': True,
        'backCameraAvailable': True,
        'userAgent': 'iPhone/iOS(17.5.1)/TCSMB',
        'deviceModel': 'iPhone',
        'vendor': 't_ios',
        'platform': 'ios',
        'randomId': uuid.uuid4().hex,
    }
    return json.dumps(blob, ensure_ascii=False, separators=(',', ':'))
