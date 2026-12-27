"""Backup do banco com o `pg_dump`, sem os dados dos mapas.

Os mapas são públicos, ocupam quase todo o banco, e `radar mapas` os refaz: copiá-los toda semana
gastaria o tráfego grátis do Neon. Para voltar um backup num banco vazio:
`gunzip -c radar-AAAA-MM-DD.sql.gz | psql -v ON_ERROR_STOP=1 ...` (veja `backend/README.md`).
"""

import gzip
import os
import re
import subprocess
from collections.abc import Iterable, Iterator
from datetime import date
from pathlib import Path

from sqlalchemy.engine import make_url

from radar.adapters.banco.conexao import HOSTS_LOCAIS
from radar.adapters.ocr import dividir_comando

GUARDADOS = 8
TEMPO_MAXIMO_S = 900
_NOME = re.compile(r"radar-(\d{4}-\d{2}-\d{2})\.sql\.gz")
# O servidor marca as colunas com `pg_attver`; o pg_dump copia a opção, mas o ALTER TABLE a recusa.
_OPCAO_RECUSADA = re.compile(rb"ALTER TABLE ONLY \S+ ALTER COLUMN \S+ SET \(pg_attver=\d+\);\r?\n?")


class BackupFalhou(Exception):
    """O backup não foi feito. A mensagem nunca traz a senha do banco."""


def _datados(pasta: Path) -> list[tuple[date, Path]]:
    """Os backups feitos por este comando, do mais velho ao mais novo."""
    if not pasta.is_dir():
        return []
    casados = ((_NOME.fullmatch(p.name), p) for p in pasta.iterdir())
    return sorted((date.fromisoformat(m[1]), p) for m, p in casados if m is not None)


def sem_opcao_recusada(linhas: Iterable[bytes]) -> Iterator[bytes]:
    """O SQL do pg_dump sem a opção de coluna que o próprio Postgres recusa ao restaurar."""
    return (linha for linha in linhas if not _OPCAO_RECUSADA.fullmatch(linha))


def ultimo_backup(pasta: Path) -> date | None:
    datados = _datados(pasta)
    return datados[-1][0] if datados else None


def _argumentos(url: str, comando: str) -> tuple[list[str], str]:
    """A linha do `pg_dump` (sem a senha) e a senha, que vai pelo ambiente."""
    partes = dividir_comando(comando)
    destino = make_url(url)
    host, cifra = destino.host, "sslmode=verify-full sslrootcert=system"
    if host in HOSTS_LOCAIS:
        cifra = "sslmode=prefer"
        if Path(partes[0]).stem == "docker":
            host = "host.docker.internal"  # dentro do container, 127.0.0.1 é o próprio container
    conexao = (
        f"host={host} port={destino.port or 5432} user={destino.username} "
        f"dbname={destino.database} {cifra} connect_timeout=30"
    )
    opcoes = ["--format=plain", "--no-owner", "--no-acl", "--exclude-table-data=mapas.*"]
    return [*partes, *opcoes, f"--dbname={conexao}"], destino.password or ""


def fazer_backup(url: str, pasta: Path, hoje: date, comando: str) -> Path:
    """Grava `radar-AAAA-MM-DD.sql.gz` e guarda só os mais novos; se falhar, nada muda na pasta."""
    argumentos, senha = _argumentos(url, comando)
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"radar-{hoje.isoformat()}.sql.gz"
    bruto = pasta / f"{destino.name}.bruto.tmp"
    temporario = pasta / f"{destino.name}.tmp"
    try:
        with bruto.open("wb") as saida:
            fim = subprocess.run(
                argumentos,
                stdout=saida,
                stderr=subprocess.PIPE,
                env={**os.environ, "PGPASSWORD": senha},
                timeout=TEMPO_MAXIMO_S,
                check=False,
            )
        if fim.returncode != 0:
            erro = fim.stderr.decode("utf-8", errors="replace").strip()
            if senha:
                erro = erro.replace(senha, "***")
            raise BackupFalhou(f"o pg_dump falhou. O Docker está ligado? {erro[-500:]}")
        with bruto.open("rb") as linhas, gzip.open(temporario, "wb") as limpo:
            limpo.writelines(sem_opcao_recusada(linhas))
        temporario.replace(destino)
    except FileNotFoundError as erro_programa:
        raise BackupFalhou(
            "não achei o programa do backup: instale ou ligue o Docker (RADAR_PG_DUMP_COMANDO)."
        ) from erro_programa
    except subprocess.TimeoutExpired:
        raise BackupFalhou("o backup passou de 15 minutos e foi interrompido.") from None
    finally:
        bruto.unlink(missing_ok=True)
        temporario.unlink(missing_ok=True)
    for _, velho in _datados(pasta)[:-GUARDADOS]:
        velho.unlink()
    return destino
