import asyncio
import contextlib
import json
import os
from pathlib import Path
from typing import Protocol

from tbank_api.auth.state import SessionState


class SessionStore(Protocol):
    async def load(self) -> SessionState | None: ...

    async def save(self, state: SessionState) -> None: ...


class MemorySessionStore:
    def __init__(self, state: SessionState | None = None) -> None:
        self.state = state

    async def load(self) -> SessionState | None:
        return self.state

    async def save(self, state: SessionState) -> None:
        self.state = state


class FileSessionStore:
    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path).expanduser()

    async def load(self) -> SessionState | None:
        return await asyncio.to_thread(self._load)

    async def save(self, state: SessionState) -> None:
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
