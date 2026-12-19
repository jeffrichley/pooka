"""Secrets: credentials the Person gives a Workspace, encrypted at rest.

`SecretStore` is the seam. Nothing here logs, prints or puts a value in an error.
"""

from typing import Protocol

import anyio
import anyio.to_thread
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pooka.db.models import SecretRow
from pooka.keystore import KeyStore


class SecretNotFoundError(Exception):
    """No Secret has that name."""


class SecretUnreadableError(Exception):
    """A Secret is stored but the key in hand cannot open it."""


class SecretStore(Protocol):
    """Keeps a Workspace's Secrets."""

    async def set(
        self, session: AsyncSession, workspace_id: str, name: str, value: str
    ) -> None:
        """Store a Secret, replacing any with that name.

        Args:
            session: The open transaction.
            workspace_id: Which Workspace.
            name: The Secret's name.
            value: Its value.
        """
        ...

    async def get(self, session: AsyncSession, workspace_id: str, name: str) -> str:
        """Read a Secret's value.

        Args:
            session: The open transaction.
            workspace_id: Which Workspace.
            name: The Secret's name.

        Returns:
            The value.
        """
        ...


class SqliteSecretStore:
    """Secrets in the `secret` table, each encrypted with a key from a `KeyStore`."""

    def __init__(self, keys: KeyStore, *, service: str) -> None:
        """Build the store.

        Args:
            keys: Where the encryption key lives.
            service: This install's key service name.
        """
        self._keys = keys
        self._service = service
        self._fernet_cache: Fernet | None = None
        self._lock = anyio.Lock()

    async def _fernet(self) -> Fernet:
        """The cipher, with the key fetched once for the life of the store.

        The key store may run a program (the Keychain's `security`), so it is asked once,
        off the event loop, and not on every read.
        """
        async with self._lock:
            if self._fernet_cache is None:
                key = await anyio.to_thread.run_sync(
                    self._keys.get_or_create, self._service
                )
                self._fernet_cache = Fernet(key)
            return self._fernet_cache

    async def set(
        self, session: AsyncSession, workspace_id: str, name: str, value: str
    ) -> None:
        """Encrypt and store a Secret, replacing any with that name.

        Args:
            session: The open transaction.
            workspace_id: Which Workspace.
            name: The Secret's name.
            value: Its value.
        """
        ciphertext = (await self._fernet()).encrypt(value.encode())
        row = await session.get(SecretRow, (workspace_id, name))
        if row is None:
            session.add(
                SecretRow(workspace_id=workspace_id, name=name, ciphertext=ciphertext)
            )
        else:
            row.ciphertext = ciphertext
        await session.flush()

    async def get(self, session: AsyncSession, workspace_id: str, name: str) -> str:
        """Decrypt and return a Secret.

        Args:
            session: The open transaction.
            workspace_id: Which Workspace.
            name: The Secret's name.

        Returns:
            The value.

        Raises:
            SecretNotFoundError: If there is no such Secret.
            SecretUnreadableError: If the key cannot open it.
        """
        ciphertext = (
            await session.execute(
                select(SecretRow.ciphertext).where(
                    SecretRow.workspace_id == workspace_id, SecretRow.name == name
                )
            )
        ).scalar_one_or_none()
        if ciphertext is None:
            message = f"no secret named {name!r}"
            raise SecretNotFoundError(message)
        try:
            return (await self._fernet()).decrypt(ciphertext).decode()
        except InvalidToken:
            message = f"secret {name!r} cannot be opened with this install's key"
            raise SecretUnreadableError(message) from None
