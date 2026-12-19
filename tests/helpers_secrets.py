"""Doubles for the key store, so no test touches the real Keychain."""

from collections.abc import Sequence
from subprocess import CompletedProcess

from cryptography.fernet import Fernet


class MemoryKeyStore:
    """A key store that keeps its keys in a dict."""

    def __init__(self) -> None:
        self.keys: dict[str, bytes] = {}

    def get_or_create(self, service: str) -> bytes:
        if service not in self.keys:
            self.keys[service] = Fernet.generate_key()
        return self.keys[service]


class FakeSecurity:
    """Stands in for the `security` program: a dict of (service, account) to value."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], str] = {}
        self.calls: list[Sequence[str]] = []
        self.stdin: list[str] = []

    def __call__(
        self, args: Sequence[str], stdin: str | None = None
    ) -> CompletedProcess[str]:
        self.calls.append(args)
        if stdin is not None:
            self.stdin.append(stdin)
            words = stdin.split()
            service = words[words.index("-s") + 1]
            account = words[words.index("-a") + 1]
            self.items[(service, account)] = words[words.index("-w") + 1]
            return CompletedProcess(args, 0, "", "")
        service = args[args.index("-s") + 1]
        account = args[args.index("-a") + 1]
        found = self.items.get((service, account))
        if found is None:
            return CompletedProcess(args, 44, "", "not found")
        return CompletedProcess(args, 0, found + "\n", "")
