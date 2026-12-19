"""Create a Pooka home."""

from pooka.config import Config, write_config
from pooka.home import Home


class HomeExistsError(Exception):
    """The home already holds an install, and `init` never overwrites one."""


def init_home(home: Home, config: Config) -> None:
    """Create the home's layout and write its `config.toml`.

    Args:
        home: Where the install lives.
        config: The settings to write.

    Raises:
        HomeExistsError: If `home` already has a `config.toml`. Nothing is touched.
    """
    if home.config_file.exists():
        message = f"{home.root} is already a Pooka home"
        raise HomeExistsError(message)
    for directory in home.directories:
        directory.mkdir(parents=True, exist_ok=True)
    write_config(home, config)
