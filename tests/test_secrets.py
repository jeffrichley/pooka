"""The Secret store: round trip, ciphertext at rest, per-install key service names."""

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from helpers_secrets import FakeSecurity, MemoryKeyStore
from pooka.core.secrets import (
    SecretNotFoundError,
    SecretUnreadableError,
    SqliteSecretStore,
)
from pooka.core.workspace import create_workspace
from pooka.db.engine import Database
from pooka.home import Home
from pooka.keystore import KeychainKeyStore, KeyStoreError, keychain_service

pytestmark = pytest.mark.anyio

PLAINTEXT = "sk-ant-very-secret-value"


class CountingKeyStore(MemoryKeyStore):
    """A key store that counts how often it is asked for a key."""

    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def get_or_create(self, service: str) -> bytes:
        self.calls += 1
        return super().get_or_create(service)


async def with_workspace(db: Database, workspace_id: str = "ws-a") -> None:
    async with db.begin() as session:
        await create_workspace(
            session, workspace_id=workspace_id, auth_mode="api_key", timezone="UTC"
        )


async def test_a_secret_set_is_read_back(db: Database) -> None:
    await with_workspace(db)
    store = SqliteSecretStore(MemoryKeyStore(), service="svc")

    async with db.begin() as session:
        await store.set(session, "ws-a", "model-credential", PLAINTEXT)
    async with db.begin() as session:
        found = await store.get(session, "ws-a", "model-credential")

    assert found == PLAINTEXT


async def test_setting_a_name_again_replaces_it(db: Database) -> None:
    await with_workspace(db)
    store = SqliteSecretStore(MemoryKeyStore(), service="svc")

    async with db.begin() as session:
        await store.set(session, "ws-a", "k", "old")
        await store.set(session, "ws-a", "k", "new")
    async with db.begin() as session:
        found = await store.get(session, "ws-a", "k")

    assert found == "new"


async def test_the_stored_ciphertext_does_not_contain_the_plaintext(
    db: Database,
) -> None:
    await with_workspace(db)
    store = SqliteSecretStore(MemoryKeyStore(), service="svc")

    async with db.begin() as session:
        await store.set(session, "ws-a", "k", PLAINTEXT)
    async with db.begin() as session:
        # Raw SQL on purpose: the store's own `get` would decrypt, and this checks the
        # bytes that sit in the database file.
        stored = (await session.execute(text("SELECT ciphertext FROM secret"))).scalar()

    assert isinstance(stored, bytes)
    assert PLAINTEXT.encode() not in stored
    assert b"very-secret" not in stored


async def test_the_key_is_fetched_once_however_many_secrets_are_read(
    db: Database,
) -> None:
    await with_workspace(db)
    keys = CountingKeyStore()
    store = SqliteSecretStore(keys, service="svc")
    async with db.begin() as session:
        await store.set(session, "ws-a", "k", PLAINTEXT)

    for _ in range(3):
        async with db.begin() as session:
            assert await store.get(session, "ws-a", "k") == PLAINTEXT

    assert keys.calls == 1


async def test_a_missing_secret_is_refused(db: Database) -> None:
    await with_workspace(db)
    store = SqliteSecretStore(MemoryKeyStore(), service="svc")

    async with db.begin() as session:
        with pytest.raises(SecretNotFoundError):
            await store.get(session, "ws-a", "nope")


async def test_a_secret_under_another_key_is_unreadable_and_says_nothing_of_it(
    db: Database,
) -> None:
    await with_workspace(db)
    async with db.begin() as session:
        await SqliteSecretStore(MemoryKeyStore(), service="svc").set(
            session, "ws-a", "k", PLAINTEXT
        )

    async with db.begin() as session:
        with pytest.raises(SecretUnreadableError) as raised:
            await SqliteSecretStore(MemoryKeyStore(), service="svc").get(
                session, "ws-a", "k"
            )

    assert PLAINTEXT not in str(raised.value)


def test_two_installs_use_different_keychain_service_names(tmp_path_factory) -> None:  # type: ignore[no-untyped-def]  # pytest's tmp_path_factory type is private
    one = Home(tmp_path_factory.mktemp("one"))
    two = Home(tmp_path_factory.mktemp("two"))

    assert keychain_service("pooka", one) != keychain_service("pooka", two)
    assert keychain_service("pooka", one) != keychain_service("pooka-dev", one)
    assert keychain_service("pooka", one) == keychain_service("pooka", one)


def test_the_keychain_adapter_creates_a_key_once_then_reuses_it() -> None:
    security = FakeSecurity()
    keys = KeychainKeyStore(security)

    first = keys.get_or_create("svc")
    second = keys.get_or_create("svc")

    assert first == second
    Fernet(first)  # a valid key
    assert len(security.stdin) == 1


def test_the_keychain_adapter_keeps_the_key_off_the_command_line() -> None:
    security = FakeSecurity()

    key = KeychainKeyStore(security).get_or_create("svc")

    assert all(key.decode() not in " ".join(call) for call in security.calls)


def test_the_keychain_adapter_keys_each_service_apart() -> None:
    keys = KeychainKeyStore(FakeSecurity())

    assert keys.get_or_create("a") != keys.get_or_create("b")


def test_a_failing_keychain_is_a_key_store_error() -> None:
    def broken(_args: object, _stdin: str | None = None) -> object:
        from subprocess import CompletedProcess

        return CompletedProcess([], 1, "", "boom")

    with pytest.raises(KeyStoreError):
        KeychainKeyStore(broken).get_or_create("svc")  # type: ignore[arg-type]  # a broken runner double, to check the Keychain error
