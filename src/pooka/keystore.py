"""The key store seam: where the key that encrypts Secrets is kept.

The real adapter keeps it in the macOS Keychain through the `security` program. Tests
use an in-memory key store and never touch the Keychain.
"""

import hashlib
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

from cryptography.fernet import Fernet

from pooka.home import Home

_SECURITY = "/usr/bin/security"
_ACCOUNT = "pooka-secret-key"
_NOT_FOUND = 44
_HOME_DIGEST_CHARS = 10


class KeyStoreError(Exception):
    """The key store could not give or keep a key."""


class KeyStore(Protocol):
    """Holds one encryption key per service name."""

    def get_or_create(self, service: str) -> bytes:
        """Return the key kept under `service`, making and keeping one if none is.

        Args:
            service: The per-install service name.

        Returns:
            A Fernet key.
        """
        ...


def keychain_service(install_name: str, home: Home) -> str:
    """Name the Keychain service for one install.

    Two installs never share one: the name carries the install name and a digest of the
    home's path, so a second install under another home gets its own key.

    Args:
        install_name: `install_name` from the install's config.
        home: The install's home.

    Returns:
        The service name.
    """
    resolved = str(Path(home.root).expanduser().resolve())
    digest = hashlib.sha256(resolved.encode()).hexdigest()[:_HOME_DIGEST_CHARS]
    return f"pooka.{install_name}.{digest}"


SecurityRunner = Callable[
    [Sequence[str], str | None], "subprocess.CompletedProcess[str]"
]
"""Runs `security` with these arguments and this stdin, and returns what it did."""


def run_security(
    args: Sequence[str], stdin: str | None = None
) -> "subprocess.CompletedProcess[str]":
    """Run the real `security` program.

    Args:
        args: Its arguments.
        stdin: Text for its standard input, if any.

    Returns:
        The finished process; a failure is the caller's to read.
    """
    return subprocess.run(
        [_SECURITY, *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


class KeychainKeyStore:
    """Keeps keys in the macOS login Keychain as generic passwords."""

    def __init__(self, runner: SecurityRunner = run_security) -> None:
        """Build the adapter.

        Args:
            runner: How to run `security`. Tests pass a fake.
        """
        self._run = runner

    def get_or_create(self, service: str) -> bytes:
        """Return the key under `service`, adding one to the Keychain if absent.

        Args:
            service: The per-install service name.

        Returns:
            A Fernet key.

        Raises:
            KeyStoreError: If the Keychain refuses.
        """
        found = self._run(
            ["find-generic-password", "-s", service, "-a", _ACCOUNT, "-w"], None
        )
        if found.returncode == 0:
            return found.stdout.strip().encode()
        if found.returncode != _NOT_FOUND:
            message = f"the Keychain refused to read the key (exit {found.returncode})"
            raise KeyStoreError(message)
        key = Fernet.generate_key()
        # The key goes in on stdin, never on the command line, where `ps` could see it.
        added = self._run(
            ["-i"],
            f"add-generic-password -s {service} -a {_ACCOUNT} -w {key.decode()} -U\n",
        )
        if added.returncode != 0:
            message = f"the Keychain refused to store the key (exit {added.returncode})"
            raise KeyStoreError(message)
        return key
