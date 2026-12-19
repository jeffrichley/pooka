"""Two installs on one host never share a web port, webhook port or launchd label."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from pooka.cli import app
from pooka.config import Config
from pooka.home import Home
from pooka.init import init_home
from pooka.installs import (
    HostRegistry,
    InstallConflictError,
    default_registry_path,
    require_free,
)

PLAIN = Config.defaults(dev=False, timezone="UTC")


@pytest.fixture
def registry(tmp_path: Path) -> HostRegistry:
    return HostRegistry(tmp_path / "registry.json")


def make_install(root: Path, config: Config, registry: HostRegistry) -> Home:
    installed = Home(root)
    init_home(installed, config)
    registry.register(installed)
    return installed


@pytest.mark.parametrize(
    "field", ["web_port", "webhook_port", "proxy_port", "launchd_label"]
)
def test_an_install_reusing_what_another_holds_is_refused(
    tmp_path: Path, registry: HostRegistry, field: str
) -> None:
    make_install(tmp_path / "first", PLAIN, registry)
    other = Config.defaults(dev=True, timezone="UTC").model_copy(
        update={field: getattr(PLAIN, field)}
    )

    with pytest.raises(InstallConflictError, match=str(getattr(PLAIN, field))):
        require_free(other, Home(tmp_path / "second"), registry)


def test_installs_with_their_own_ports_and_label_coexist(
    tmp_path: Path, registry: HostRegistry
) -> None:
    make_install(tmp_path / "first", PLAIN, registry)
    dev = Config.defaults(dev=True, timezone="UTC")

    require_free(dev, Home(tmp_path / "second"), registry)


def test_an_install_does_not_conflict_with_itself(
    tmp_path: Path, registry: HostRegistry
) -> None:
    first = make_install(tmp_path / "first", PLAIN, registry)

    require_free(PLAIN, first, registry)


def test_an_install_whose_home_was_deleted_frees_its_ports(
    tmp_path: Path, registry: HostRegistry
) -> None:
    first = make_install(tmp_path / "first", PLAIN, registry)
    (first.config_file).unlink()

    require_free(PLAIN, Home(tmp_path / "second"), registry)


def test_a_missing_or_garbled_registry_lists_nothing(tmp_path: Path) -> None:
    missing = HostRegistry(tmp_path / "nope.json")
    garbled = HostRegistry(tmp_path / "garbled.json")
    garbled.path.write_text("{not json")
    wrong_shape = HostRegistry(tmp_path / "shape.json")
    wrong_shape.path.write_text('{"a": 1}')

    assert missing.homes() == garbled.homes() == wrong_shape.homes() == []


def test_registering_twice_lists_the_install_once(
    tmp_path: Path, registry: HostRegistry
) -> None:
    first = make_install(tmp_path / "first", PLAIN, registry)
    registry.register(first)

    assert registry.homes() == [Home((tmp_path / "first").resolve())]


def test_an_install_with_an_unreadable_config_claims_nothing(
    tmp_path: Path, registry: HostRegistry
) -> None:
    first = make_install(tmp_path / "first", PLAIN, registry)
    first.config_file.write_text("nonsense = [")

    require_free(PLAIN, Home(tmp_path / "second"), registry)


def test_init_on_a_second_home_reusing_the_defaults_is_refused(
    cli: CliRunner, tmp_path: Path
) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    assert cli.invoke(app, ["init", "--home", str(first)]).exit_code == 0

    result = cli.invoke(app, ["init", "--home", str(second)])

    assert result.exit_code == 1
    assert "8420" in result.output
    assert not second.exists()


def test_init_of_a_dev_install_beside_the_default_one_succeeds(
    cli: CliRunner, tmp_path: Path
) -> None:
    cli.invoke(app, ["init", "--home", str(tmp_path / "first")])

    result = cli.invoke(app, ["init", "--home", str(tmp_path / "dev"), "--dev"])

    assert result.exit_code == 0


def test_init_records_the_install_in_the_hosts_registry(
    cli: CliRunner, home: Path
) -> None:
    cli.invoke(app, ["init", "--home", str(home)])

    registry = HostRegistry(default_registry_path(Path.home()))
    assert registry.homes() == [Home(home.resolve())]
