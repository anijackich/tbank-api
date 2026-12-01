from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, SecretStr

from tbank_api.protocol.device import auth_fingerprint, new_device_id
from tbank_api.protocol.request import Credentials, wide_cookie

_MAX_TOKEN_AGE_S = 6000
_EXPIRY_MARGIN_S = 600


class TokenGrant(BaseModel):
    model_config = ConfigDict(extra='ignore')

    access_token: str
    refresh_token: str | None = None
    expires_in: int | None = None
    mobile: dict[str, Any] = {}

    @property
    def session_id(self) -> str | None:
        return self.mobile.get('sessionid')


class SessionState(BaseModel):
    """Device identity and tokens of a logged-in session.

    Produced by `LoginFlow` and kept in a `SessionStore`. Tokens are `SecretStr`, so
    they do not leak into `repr` or logs; use `to_storage` to serialize them.
    """

    model_config = ConfigDict(frozen=True)

    device_id: str
    fingerprint: str
    session_id: SecretStr = SecretStr('')
    access_token: SecretStr = SecretStr('')
    refresh_token: SecretStr = SecretStr('')
    expires_in: int = 7199
    minted_at: float | None = None
    sso_cookies: dict[str, SecretStr] = {}

    @classmethod
    def new_device(cls) -> SessionState:
        """Create an unauthenticated state for a new device with a random id."""
        device_id = new_device_id()
        return cls(device_id=device_id, fingerprint=auth_fingerprint(device_id))

    @property
    def authenticated(self) -> bool:
        """Whether the state holds a session id and an access token."""
        return bool(self.session_id.get_secret_value() and self.access_token.get_secret_value())

    @property
    def can_relogin(self) -> bool:
        """Whether SSO cookies allow logging in again without user input."""
        return bool(self.sso_cookies)

    def plain_sso_cookies(self) -> dict[str, str]:
        """Return SSO cookies with their values revealed."""
        return {name: value.get_secret_value() for name, value in self.sso_cookies.items()}

    def needs_mint(self, now: float) -> bool:
        """Whether the access token should be renewed.

        Args:
            now: Current Unix time in seconds.
        """
        if self.minted_at is None:
            return True
        max_age = min(_MAX_TOKEN_AGE_S, max(60, self.expires_in - _EXPIRY_MARGIN_S))
        return now - self.minted_at > max_age

    def credentials(self) -> Credentials:
        """Return the values that authorize API requests."""
        return Credentials(
            session_id=self.session_id.get_secret_value(),
            access_token=self.access_token.get_secret_value(),
            device_id=self.device_id,
            cookie=wide_cookie(self.plain_sso_cookies()),
        )

    def with_grant(
        self, grant: TokenGrant, now: float, sso_cookies: dict[str, str] | None = None
    ) -> SessionState:
        """Return a copy updated with newly issued tokens.

        Args:
            grant: Token response of the identity server.
            now: Unix time the tokens were issued at.
            sso_cookies: New SSO cookies; the current ones are kept when `None`.
        """
        update: dict[str, Any] = {
            'access_token': SecretStr(grant.access_token),
            'minted_at': now,
        }
        if grant.refresh_token:
            update['refresh_token'] = SecretStr(grant.refresh_token)
        if grant.expires_in:
            update['expires_in'] = grant.expires_in
        if grant.session_id:
            update['session_id'] = SecretStr(grant.session_id)
        if sso_cookies is not None:
            update['sso_cookies'] = {k: SecretStr(v) for k, v in sso_cookies.items()}
        return self.model_copy(update=update)

    def to_storage(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dict with secrets revealed."""
        return {
            'device_id': self.device_id,
            'fingerprint': self.fingerprint,
            'session_id': self.session_id.get_secret_value(),
            'access_token': self.access_token.get_secret_value(),
            'refresh_token': self.refresh_token.get_secret_value(),
            'expires_in': self.expires_in,
            'minted_at': self.minted_at,
            'sso_cookies': self.plain_sso_cookies(),
        }

    @classmethod
    def from_storage(cls, data: dict[str, Any]) -> SessionState:
        """Restore a state produced by `to_storage`.

        Args:
            data: Result of `to_storage`.
        """
        return cls.model_validate(data)
