import subprocess
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from radar.adapters.backup import BackupFalhou, fazer_backup, ultimo_backup

NEON = "postgresql://dono:s%40nha-secreta@ep-x.sa-east-1.aws.neon.tech/neondb?sslmode=require"
COMANDO = "docker run --rm -i -e PGPASSWORD imagem pg_dump"
HOJE = date(2026, 12, 28)


class Processo:
    """O `pg_dump` de mentira: escreve na saída e termina com o código pedido."""

    def __init__(self, codigo: int = 0, erro: bytes = b"") -> None:
        self.codigo, self.erro = codigo, erro
        self.argumentos: list[str] = []
        self.ambiente: dict[str, str] = {}

    def __call__(
        self, argumentos: list[str], *, stdout: Any, env: dict[str, str], **_: Any
    ) -> subprocess.CompletedProcess[bytes]:
        self.argumentos, self.ambiente = argumentos, env
        stdout.write(b"PGDMP dados")
        return subprocess.CompletedProcess(argumentos, self.codigo, stderr=self.erro)


@pytest.fixture
def processo(monkeypatch: pytest.MonkeyPatch) -> Processo:
    p = Processo()
    monkeypatch.setattr("radar.adapters.backup.subprocess.run", p)
    return p


def test_grava_sem_os_mapas_e_sem_a_senha_nos_argumentos(
    tmp_path: Path, processo: Processo
) -> None:
    arquivo = fazer_backup(NEON, tmp_path, HOJE, COMANDO)
    assert arquivo == tmp_path / "radar-2026-12-28.dump"
    assert arquivo.read_bytes() == b"PGDMP dados"
    linha = " ".join(processo.argumentos)
    assert "--exclude-table-data=mapas.*" in linha and "--format=custom" in linha
    assert "sslmode=verify-full" in linha and "sslrootcert=system" in linha
    assert "nha-secreta" not in linha
    assert processo.ambiente["PGPASSWORD"] == "s@nha-secreta"


def test_banco_deste_pc_visto_de_dentro_do_container(tmp_path: Path, processo: Processo) -> None:
    local = "postgresql+pg8000://radar:x@127.0.0.1:5432/radar"
    fazer_backup(local, tmp_path, HOJE, COMANDO)
    assert "host=host.docker.internal" in " ".join(processo.argumentos)
    fazer_backup(local, tmp_path, HOJE, "pg_dump")
    assert "host=127.0.0.1" in " ".join(processo.argumentos)


def test_falha_nao_deixa_arquivo_nem_estraga_o_anterior(tmp_path: Path, processo: Processo) -> None:
    anterior = tmp_path / "radar-2026-12-28.dump"
    anterior.write_bytes(b"bom")
    processo.codigo, processo.erro = 1, b"connection failed: s@nha-secreta"
    with pytest.raises(BackupFalhou) as erro:
        fazer_backup(NEON, tmp_path, HOJE, COMANDO)
    assert "connection failed" in str(erro.value) and "nha-secreta" not in str(erro.value)
    assert [p.name for p in tmp_path.iterdir()] == [anterior.name]
    assert anterior.read_bytes() == b"bom"


def test_sem_o_docker_a_mensagem_diz_o_que_fazer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def sem_programa(*_a: Any, **_k: Any) -> None:
        raise FileNotFoundError

    monkeypatch.setattr("radar.adapters.backup.subprocess.run", sem_programa)
    with pytest.raises(BackupFalhou, match="Docker"):
        fazer_backup(NEON, tmp_path, HOJE, COMANDO)
    assert list(tmp_path.iterdir()) == []


def test_guarda_os_8_mais_novos_e_so_mexe_nos_seus(tmp_path: Path, processo: Processo) -> None:
    for dia in range(1, 10):
        (tmp_path / f"radar-2026-11-{dia:02}.dump").write_bytes(b"x")
    meu = tmp_path / "radar-antes-da-virada.dump"
    meu.write_bytes(b"x")
    fazer_backup(NEON, tmp_path, HOJE, COMANDO)
    datados = sorted(p.name for p in tmp_path.glob("radar-2026-*.dump"))
    assert len(datados) == 8 and datados[0] == "radar-2026-11-03.dump"
    assert datados[-1] == "radar-2026-12-28.dump" and meu.exists()


def test_ultimo_backup(tmp_path: Path) -> None:
    assert ultimo_backup(tmp_path / "nao-existe") is None
    (tmp_path / "radar-2026-12-01.dump").write_bytes(b"x")
    (tmp_path / "radar-2026-12-20.dump").write_bytes(b"x")
    (tmp_path / "radar-2026-12-27.dump.tmp").write_bytes(b"x")
    assert ultimo_backup(tmp_path) == date(2026, 12, 20)
