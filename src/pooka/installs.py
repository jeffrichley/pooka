"""The Installs on this host, so two of them never claim the same port or label.

Discovery is a host registry: a small JSON file listing the home of every Install that
`pooka init` made on this machine. The registry holds paths only. Each Install's ports
and label are read live from its own `config.toml`, so a changed or deleted Install
never leaves a stale claim behind.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from pooka.config import Config, ConfigError, load_config
from pooka.home import Home

_REGISTRY_PARTS = (".config", "pooka", "installs.json")


class InstallConflictError(Exception):
    """Another Install on this host already uses a port or label."""


def default_registry_path(user_home: Path) -> Path:
    """Where the host registry lives.

    Args:
        user_home: The user's home directory.

    Returns:
        The registry file's path.
    """
    return user_home.joinpath(*_REGISTRY_PARTS)


@dataclass(frozen=True)
class HostRegistry:
    """The homes of the Installs on this host, kept in one file."""

    path: Path

    def homes(self) -> list[Home]:
        """List the registered Installs whose home still holds a config.

        Returns:
            The homes, in registration order.
        """
        try:
            raw = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return []
        if not isinstance(raw, list):
            return []
        homes = [Home(Path(item)) for item in raw if isinstance(item, str)]
        return [home for home in homes if home.config_file.is_file()]

    def register(self, home: Home) -> None:
        """Add an Install, once.

        Args:
            home: The Install's home.
        """
        roots = [str(known.root) for known in self.homes()]
        root = str(home.root.resolve())
        if root not in roots:
            roots.append(root)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(roots, indent=2))


def find_conflicts(config: Config, home: Home, registry: HostRegistry) -> list[str]:
    """Name every web port, webhook port or launchd label another Install holds.

    Args:
        config: The settings the new Install wants.
        home: The new Install's home. It is never in conflict with itself.
        registry: The Installs already on this host.

    Returns:
        One message per clash. Empty when the Install is free to exist.
    """
    claims = {
        "web port": config.web_port,
        "webhook port": config.webhook_port,
        "proxy port": config.proxy_port,
        "launchd label": config.launchd_label,
    }
    clashes: list[str] = []
    for other in registry.homes():
        if other.root.resolve() == home.root.resolve():
            continue
        try:
            theirs = load_config(other)
        except ConfigError:
            continue
        held = {
            "web port": theirs.web_port,
            "webhook port": theirs.webhook_port,
            "proxy port": theirs.proxy_port,
            "launchd label": theirs.launchd_label,
        }
        clashes.extend(
            f"{name} {value} is already used by the install at {other.root}"
            for name, value in claims.items()
            if held[name] == value
        )
    return clashes


def require_free(config: Config, home: Home, registry: HostRegistry) -> None:
    """Refuse an Install that would share a port or label with another.

    Args:
        config: The settings the new Install wants.
        home: The new Install's home.
        registry: The Installs already on this host.

    Raises:
        InstallConflictError: If any web port, webhook port or launchd label is taken.
    """
    clashes = find_conflicts(config, home, registry)
    if clashes:
        raise InstallConflictError("; ".join(clashes))
