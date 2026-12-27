from datetime import date
from pathlib import Path

import pytest

from radar.adapters.backup import BackupFalhou
from radar.cli.main import app
from tests.cli import _env, runner
from tests.cli.test_ciclo_cli import AGORA

URL = "postgresql+pg8000://radar:x@127.0.0.1:1/radar"


@pytest.fixture
def feitos(monkeypatch: pytest.MonkeyPatch) -> list[date]:
    dias: list[date] = []

    def fazer(_url: str, pasta: Path, hoje: date, _comando: str) -> Path:
        dias.append(hoje)
        pasta.mkdir(parents=True, exist_ok=True)
        arquivo = pasta / f"radar-{hoje.isoformat()}.sql.gz"
        arquivo.write_bytes(b"x")
        return arquivo

    monkeypatch.setattr("radar.cli.backup.fazer_backup", fazer)
    monkeypatch.setattr("radar.cli.backup._hoje", lambda: AGORA.date())
    return dias


def _rodar(tmp_path: Path, *extra: str) -> tuple[int, str]:
    r = runner.invoke(app, ["backup", "--dados-dir", str(tmp_path), *extra], env=_env(URL))
    return r.exit_code, r.output


def test_um_por_semana(tmp_path: Path, feitos: list[date]) -> None:
    codigo, saida = _rodar(tmp_path)
    assert codigo == 0 and "Backup gravado" in saida
    codigo, saida = _rodar(tmp_path)
    assert codigo == 0 and "Nada a fazer" in saida and len(feitos) == 1
    assert _rodar(tmp_path, "--agora")[0] == 0 and len(feitos) == 2


def test_falha_sai_com_1(
    tmp_path: Path, feitos: list[date], monkeypatch: pytest.MonkeyPatch
) -> None:
    def falhar(*_a: object) -> Path:
        raise BackupFalhou("ligue o Docker")

    monkeypatch.setattr("radar.cli.backup.fazer_backup", falhar)
    codigo, saida = _rodar(tmp_path)
    assert codigo == 1 and "ligue o Docker" in saida
