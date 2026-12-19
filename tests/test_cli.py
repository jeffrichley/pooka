from importlib.metadata import version

from typer.testing import CliRunner

from pooka.cli import app


def test_version_flag_prints_the_installed_version(cli: CliRunner) -> None:
    result = cli.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.output.strip() == version("pooka")
