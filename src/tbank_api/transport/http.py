import logging
import re
from http.cookiejar import Cookie, CookieJar
from types import TracebackType
from typing import Any, Self

import httpx

from tbank_api.errors import TransportError
from tbank_api.protocol.request import HttpRequest
from tbank_api.transport.tls import ssl_context

logger = logging.getLogger('tbank_api')

_SECRET_QUERY = re.compile(r'(?i)\b(sessionid|access_token|refresh_token|code)=[^&\s]+')


def redact(text: str) -> str:
    return _SECRET_QUERY.sub(r'\1=***', text)


class _RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = ()
        return True


_HTTPX_REDACTION = _RedactingFilter()


class _NoCookies(CookieJar):
    def set_cookie(self, cookie: Cookie) -> None:
        return None

    def extract_cookies(self, response: Any, request: Any) -> None:
        return None


class HttpTransport:
    def __init__(
        self,
        *,
        proxy: str | None = None,
        timeout: float = 30.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        logging.getLogger('httpx').addFilter(_HTTPX_REDACTION)
        self._client = client or httpx.AsyncClient(
            verify=ssl_context(),
            proxy=proxy,
            timeout=timeout,
            cookies=_NoCookies(),
            follow_redirects=False,
        )

    async def send(self, request: HttpRequest) -> httpx.Response:
        logger.debug('%s %s', request.method, redact(request.url))
        try:
            response = await self._client.request(
                request.method,
                request.url,
                headers=dict(request.headers),
                content=request.content or None,
            )
        except httpx.HTTPError as exc:
            raise TransportError(f'{type(exc).__name__}: {redact(str(exc))}') from None
        logger.debug('%s %s -> %s', request.method, redact(request.url), response.status_code)
        return response

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()
