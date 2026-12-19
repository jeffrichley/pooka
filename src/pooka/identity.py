"""The verifier port: turn a request into the subject who is asking (ADRs 0004, 0007)."""

from collections.abc import Mapping
from typing import Protocol

from pooka.config import Config

TAILSCALE_HEADER = "Tailscale-User-Login"
"""Tailscale Serve adds this to every request and strips any client-sent copy."""

DEV_SUBJECT = "dev@pooka.local"
"""The one subject the dev adapter signs in, on installs that say they are dev."""


class Verifier(Protocol):
    """Turns a request's headers into a subject, or `None` when it carries none."""

    def subject(self, headers: Mapping[str, str]) -> str | None:
        """Name who is asking.

        Args:
            headers: The request's headers, looked up case-insensitively.

        Returns:
            The subject, or `None` if the request has no identity.
        """
        ...


class TailscaleVerifier:
    """Reads the subject from the `Tailscale-User-Login` header."""

    def subject(self, headers: Mapping[str, str]) -> str | None:
        """Name who is asking.

        Args:
            headers: The request's headers.

        Returns:
            The tailnet login, or `None` if the header is missing or empty.
        """
        return headers.get(TAILSCALE_HEADER) or None


class DevVerifier:
    """Signs every request in as one fixed subject. For dev installs only."""

    def subject(self, headers: Mapping[str, str]) -> str | None:  # noqa: ARG002 (the Verifier protocol passes headers; a dev install needs none)
        """Name who is asking.

        Args:
            headers: The request's headers, ignored.

        Returns:
            The fixed dev subject.
        """
        return DEV_SUBJECT


def verifier_for(config: Config) -> Verifier:
    """Pick the adapter an install's config names.

    The config refuses the dev adapter on a non-dev install when it is loaded.

    Args:
        config: The install's settings.

    Returns:
        The adapter.
    """
    if config.login_adapter == "dev":
        return DevVerifier()
    return TailscaleVerifier()
