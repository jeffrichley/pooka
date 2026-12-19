"""Structured logging for the long-running server."""

import structlog


def configure_logging() -> None:
    """Send structured log lines to stderr, which launchd captures into `logs/`."""
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.KeyValueRenderer(key_order=["timestamp", "level"]),
        ],
    )
