from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from tbank_api.protocol.device import DeviceProfile


class TBankSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='TBANK_', env_nested_delimiter='__')

    device: DeviceProfile = Field(default_factory=DeviceProfile)
    proxy: str | None = None
    timeout: float = 30.0
