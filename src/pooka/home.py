"""The Pooka home: where one install keeps everything it owns."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

HOME_ENV_VAR = "POOKA_HOME"
_DEFAULT_DIRNAME = ".pooka"


def resolve_home(
    option: Path | None, environ: Mapping[str, str], user_home: Path
) -> Path:
    """Pick the home: the explicit option, else `POOKA_HOME`, else `~/.pooka`.

    Args:
        option: The `--home` value, if one was given.
        environ: The process environment.
        user_home: The user's home directory.

    Returns:
        The directory this install lives in.
    """
    if option is not None:
        return option.expanduser()
    from_env = environ.get(HOME_ENV_VAR)
    if from_env:
        return Path(from_env).expanduser()
    return user_home / _DEFAULT_DIRNAME


@dataclass(frozen=True)
class Home:
    """The folders of one install, named once so nothing else spells a path."""

    root: Path

    @property
    def state(self) -> Path:
        """The database, `config.toml` and lock file."""
        return self.root / "state"

    @property
    def config_file(self) -> Path:
        """The per-install settings."""
        return self.state / "config.toml"

    @property
    def db_file(self) -> Path:
        """The SQLite database."""
        return self.state / "pooka.db"

    @property
    def lock_file(self) -> Path:
        """Held by the one `pooka serve` that owns this home."""
        return self.state / "serve.lock"

    @property
    def teams(self) -> Path:
        """One folder per Team: the only place its Runs read or write."""
        return self.root / "teams"

    @property
    def runtime(self) -> Path:
        """Each Agent's runtime folder, outside its Team's folder."""
        return self.root / "runtime"

    @property
    def runs(self) -> Path:
        """Run transcripts."""
        return self.root / "runs"

    @property
    def logs(self) -> Path:
        """Service logs."""
        return self.root / "logs"

    @property
    def backups(self) -> Path:
        """Database backups, taken on every start."""
        return self.root / "backups"

    @property
    def directories(self) -> tuple[Path, ...]:
        """Every folder `init` creates."""
        return (
            self.state,
            self.teams,
            self.runtime,
            self.runs,
            self.logs,
            self.backups,
        )
