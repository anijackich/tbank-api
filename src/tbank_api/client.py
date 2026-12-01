from types import TracebackType
from typing import Self

from tbank_api.api.accounts import AccountsApi
from tbank_api.api.analytics import AnalyticsApi
from tbank_api.api.caller import ApiCaller
from tbank_api.api.cards import CardsApi
from tbank_api.api.invest import InvestApi
from tbank_api.api.operations import OperationsApi
from tbank_api.api.payments.service import PaymentsApi
from tbank_api.api.products import DocumentsApi, ProductsApi
from tbank_api.auth.login import LoginFlow
from tbank_api.auth.manager import SessionManager
from tbank_api.auth.store import MemorySessionStore, SessionStore
from tbank_api.config import TBankSettings
from tbank_api.transport.http import HttpTransport


class TBankClient:
    """Entry point of the library: one device logged into one T-Bank account.

    Use it as an async context manager, which loads the saved session on entry
    and closes the HTTP connections on exit.

    Args:
        store: Where the session is kept between runs; in memory by default.
        settings: Device profile, proxy and timeout; read from `TBANK_*` env by default.
        transport: Custom HTTP transport, mainly for tests.

    Attributes:
        accounts: Accounts, balances and requisites.
        operations: Operation history.
        analytics: Spending and income analytics.
        cards: Card limits and credentials.
        invest: Brokerage, InvestBox and pension data.
        products: Other bank products and profile data.
        documents: Bank documents and payment receipts.
        payments: Transfers and bill payments.
    """

    def __init__(
        self,
        *,
        store: SessionStore | None = None,
        settings: TBankSettings | None = None,
        transport: HttpTransport | None = None,
    ) -> None:
        settings = settings or TBankSettings()
        self._transport = transport or HttpTransport(
            proxy=settings.proxy, timeout=settings.timeout
        )
        self._sessions = SessionManager(self._transport, store or MemorySessionStore())
        caller = ApiCaller(self._transport, self._sessions)

        self.accounts = AccountsApi(caller)
        self.operations = OperationsApi(caller)
        self.analytics = AnalyticsApi(caller)
        self.cards = CardsApi(caller, settings.device)
        self.invest = InvestApi(caller)
        self.products = ProductsApi(caller)
        self.documents = DocumentsApi(caller)
        self.payments = PaymentsApi(caller, self.accounts, settings.device)

    @property
    def authenticated(self) -> bool:
        """Whether a logged-in session is loaded."""
        return self._sessions.authenticated

    def login(self) -> LoginFlow:
        """Start an interactive login that replaces the current session."""
        return LoginFlow(self._sessions)

    async def open(self) -> None:
        """Load the saved session. Called on entering `async with`."""
        await self._sessions.load()

    async def aclose(self) -> None:
        """Close HTTP connections. Called on leaving `async with`."""
        await self._transport.aclose()

    async def __aenter__(self) -> Self:
        await self.open()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()
