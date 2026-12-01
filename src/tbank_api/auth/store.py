import asyncio
import contextlib
import json
import os
from pathlib import Path
from typing import Protocol

from tbank_api.auth.state import SessionState


class SessionStore(Protocol):
    """Persistence of the session between runs. Implement it for custom storage."""

    async def load(self) -> SessionState | None:
        """Return the saved session, or `None` if there is none."""
        ...

    async def save(self, state: SessionState) -> None:
        """Persist the session, replacing the previous one.

        Args:
            state: Session to persist.
        """
        ...


class MemorySessionStore:
    """Keeps the session in memory only; it is lost when the process exits.

    Args:
        state: Session to start with.
    """

    def __init__(self, state: SessionState | None = None) -> None:
        self.state = state

    async def load(self) -> SessionState | None:
        """Return the kept session, or `None` if there is none."""
        return self.state

    async def save(self, state: SessionState) -> None:
        """Replace the kept session.

        Args:
            state: Session to keep.
        """
        self.state = state


class FileSessionStore:
    """Keeps the session in a JSON file readable only by its owner.

    The file holds live tokens in plain text: keep it out of version control and backups.
    It is replaced atomically on every save.

    Args:
        path: Session file; `~` is expanded.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path).expanduser()

    async def load(self) -> SessionState | None:
        """Read the session from the file, or return `None` if the file does not exist."""
        return await asyncio.to_thread(self._load)

    async def save(self, state: SessionState) -> None:
        """Write the session to the file with mode 0600, creating parent directories.

        Args:
            state: Session to write.
        """
        await asyncio.to_thread(self._save, state)

    def _load(self) -> SessionState | None:
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return None
        return SessionState.from_storage(data)

    def _save(self, state: SessionState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_name(f'{self.path.name}.{os.getpid()}.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                json.dump(state.to_storage(), fh, ensure_ascii=False)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            with contextlib.suppress(OSError):
                tmp.unlink()
            raise
