"""Per-install settings, kept in `state/config.toml`.

Config is install settings, not Team shape, so editing it is not a Change.
"""

import os
import tomllib
from typing import Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import tomli_w
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from pooka.home import Home

_ZONEINFO_MARKER = "zoneinfo/"
_DEFAULT_CANARY_MODEL = "claude-haiku-4-5"


class ConfigError(Exception):
    """The config file is missing or does not hold valid settings."""


def detect_timezone() -> str:
    """Name the machine's timezone, or `UTC` if it can't be told.

    Returns:
        An IANA name such as `America/New_York`.
    """
    target = os.path.realpath("/etc/localtime")
    _, marker, name = target.partition(_ZONEINFO_MARKER)
    return name if marker and name else "UTC"


class Config(BaseModel):
    """The settings one install runs with."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    install_name: str
    launchd_label: str
    web_port: int
    webhook_port: int
    proxy_port: int = 8422
    tailscale_https_port: int
    login_adapter: Literal["tailscale", "dev"]
    dev_install: bool
    timezone: str
    max_concurrent_runs: int
    canary_model: str

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            message = f"unknown timezone {value!r}"
            raise ValueError(message) from error
        return value

    @model_validator(mode="after")
    def _dev_adapter_needs_a_dev_install(self) -> Self:
        if self.login_adapter == "dev" and not self.dev_install:
            message = "the dev login adapter is only allowed on a dev install"
            raise ValueError(message)
        return self

    @classmethod
    def defaults(cls, *, dev: bool, timezone: str) -> Self:
        """Build the settings a fresh install starts with.

        A dev install gets its own name, label and ports, so it can run beside the
        default install without touching it.

        Args:
            dev: Whether this is a dev install.
            timezone: The Workspace's IANA timezone.

        Returns:
            The default settings.
        """
        return cls(
            install_name="pooka-dev" if dev else "pooka",
            launchd_label="pooka.dev.serve" if dev else "pooka.serve",
            web_port=8430 if dev else 8420,
            webhook_port=8431 if dev else 8421,
            proxy_port=8432 if dev else 8422,
            tailscale_https_port=8443 if dev else 443,
            login_adapter="dev" if dev else "tailscale",
            dev_install=dev,
            timezone=timezone,
            max_concurrent_runs=3,
            canary_model=_DEFAULT_CANARY_MODEL,
        )


def write_config(home: Home, config: Config) -> None:
    """Write `state/config.toml`.

    Args:
        home: The install's home. Its `state/` folder must exist.
        config: The settings to write.
    """
    home.config_file.write_text(tomli_w.dumps(config.model_dump()))


def load_config(home: Home) -> Config:
    """Read `state/config.toml`.

    Args:
        home: The install's home.

    Returns:
        The install's settings.

    Raises:
        ConfigError: If the file is missing or holds invalid settings.
    """
    try:
        raw = tomllib.loads(home.config_file.read_text())
        return Config.model_validate(raw)
    except (OSError, tomllib.TOMLDecodeError, ValueError) as error:
        message = f"cannot load {home.config_file}: {error}"
        raise ConfigError(message) from error
