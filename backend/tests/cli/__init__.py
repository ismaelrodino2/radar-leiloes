from pathlib import Path

from typer.testing import CliRunner, Result

from radar.cli.main import app
from tests.fabricas import TOML_VALIDO

runner = CliRunner()
ENV = {"COLUMNS": "200"}
AVISO = "Estudo e triagem, não assessoria jurídica nem financeira."


def _arquivos(tmp_path: Path, csv: bytes, toml: str = TOML_VALIDO) -> tuple[Path, Path]:
    arquivo = tmp_path / "lista.csv"
    arquivo.write_bytes(csv)
    config = tmp_path / "preferencias.toml"
    config.write_text(toml, encoding="utf-8")
    return arquivo, config


def _env(url_teste: str) -> dict[str, str]:
    return {**ENV, "RADAR_DATABASE_URL": url_teste, "RADAR_INTERVALO_MINIMO_MINUTOS": "60"}


def _invocar_banco(url_teste: str, *args: str | Path) -> Result:
    return runner.invoke(app, [str(a) for a in args], env=_env(url_teste))
