from typer.testing import CliRunner

from radar.cli.main import app

runner = CliRunner()


def test_help_lista_comando_funil() -> None:
    resultado = runner.invoke(app, ["--help"])
    assert resultado.exit_code == 0
    assert "funil" in resultado.output
