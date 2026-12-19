import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pooka.cli import app
from pooka.config import Config, ConfigError, detect_timezone, load_config
from pooka.home import Home

LAYOUT = ["state", "teams", "runtime", "runs", "logs", "backups"]


def read_config(home: Path) -> dict[str, object]:
    return tomllib.loads((home / "state" / "config.toml").read_text())


def test_init_creates_the_home_layout(cli: CliRunner, home: Path) -> None:
    result = cli.invoke(app, ["init", "--home", str(home)])

    assert result.exit_code == 0
    for name in LAYOUT:
        assert (home / name).is_dir()
    assert (home / "state" / "config.toml").is_file()


def test_init_writes_the_default_settings(cli: CliRunner, home: Path) -> None:
    cli.invoke(app, ["init", "--home", str(home), "--timezone", "Europe/Dublin"])

    config = read_config(home)
    assert config["max_concurrent_runs"] == 3
    assert config["timezone"] == "Europe/Dublin"
    assert config["login_adapter"] == "tailscale"
    assert config["dev_install"] is False
    for key in ("install_name", "launchd_label", "canary_model"):
        assert isinstance(config[key], str)
        assert config[key]
    ports = [config["web_port"], config["webhook_port"], config["tailscale_https_port"]]
    assert all(isinstance(port, int) for port in ports)
    assert len(set(ports)) == 3


def test_init_dev_writes_a_dev_install(cli: CliRunner, home: Path) -> None:
    cli.invoke(app, ["init", "--home", str(home), "--dev"])

    config = read_config(home)
    assert config["dev_install"] is True
    assert config["login_adapter"] == "dev"


def test_a_dev_install_does_not_share_ports_or_label_with_the_default(
    cli: CliRunner, tmp_path: Path
) -> None:
    plain, dev = tmp_path / "plain", tmp_path / "dev"
    cli.invoke(app, ["init", "--home", str(plain)])
    cli.invoke(app, ["init", "--home", str(dev), "--dev"])

    a, b = read_config(plain), read_config(dev)
    for key in ("web_port", "webhook_port", "tailscale_https_port", "launchd_label"):
        assert a[key] != b[key]


def test_the_written_config_loads_back(cli: CliRunner, home: Path) -> None:
    cli.invoke(app, ["init", "--home", str(home), "--dev"])

    config = load_config(Home(home))

    assert config == Config.defaults(dev=True, timezone=config.timezone)


def test_init_prints_where_the_home_is(cli: CliRunner, home: Path) -> None:
    result = cli.invoke(app, ["init", "--home", str(home)])

    assert str(home) in result.output.replace("\n", "")


def test_init_uses_pooka_home_when_no_option_is_given(
    cli: CliRunner, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("POOKA_HOME", str(home))

    result = cli.invoke(app, ["init"])

    assert result.exit_code == 0
    assert (home / "state" / "config.toml").is_file()


def test_the_home_option_beats_pooka_home(
    cli: CliRunner, home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("POOKA_HOME", str(tmp_path / "from-env"))

    cli.invoke(app, ["init", "--home", str(home)])

    assert (home / "state" / "config.toml").is_file()
    assert not (tmp_path / "from-env").exists()


def test_init_defaults_to_dot_pooka_under_the_user_home(
    cli: CliRunner, tmp_path: Path
) -> None:
    result = cli.invoke(app, ["init"])

    assert result.exit_code == 0
    assert (tmp_path / "user-home" / ".pooka" / "state" / "config.toml").is_file()


def test_init_refuses_an_existing_home_and_changes_nothing(
    cli: CliRunner, home: Path
) -> None:
    cli.invoke(app, ["init", "--home", str(home)])
    config_path = home / "state" / "config.toml"
    config_path.write_text(config_path.read_text() + "# edited by hand\n")
    before = config_path.read_text()

    result = cli.invoke(app, ["init", "--home", str(home), "--dev"])

    assert result.exit_code == 1
    assert config_path.read_text() == before


def test_init_rejects_an_unknown_timezone(cli: CliRunner, home: Path) -> None:
    result = cli.invoke(app, ["init", "--home", str(home), "--timezone", "Mars/Base"])

    assert result.exit_code != 0
    assert not home.exists()


def test_config_refuses_the_dev_adapter_on_a_non_dev_install() -> None:
    with pytest.raises(ValueError, match="dev"):
        Config.model_validate(
            {
                **Config.defaults(dev=False, timezone="UTC").model_dump(),
                "login_adapter": "dev",
            }
        )


def test_loading_a_missing_config_is_a_config_error(home: Path) -> None:
    with pytest.raises(ConfigError):
        load_config(Home(home))


def test_detect_timezone_reads_the_zoneinfo_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "pooka.config.os.path.realpath",
        lambda _path: "/var/db/timezone/zoneinfo/Asia/Tokyo",
    )

    assert detect_timezone() == "Asia/Tokyo"


def test_detect_timezone_falls_back_to_utc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pooka.config.os.path.realpath", lambda _path: "/etc/localtime")

    assert detect_timezone() == "UTC"


def test_the_canary_model_defaults_to_haiku_5_5() -> None:
    assert Config.defaults(dev=False, timezone="UTC").canary_model == "claude-haiku-5-5"
