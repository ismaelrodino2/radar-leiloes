"""`radar backup`: uma cópia do banco por semana em `dados/backups/`."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated

import typer

from radar.adapters.ambiente import AmbienteInvalido, carregar_ambiente
from radar.adapters.backup import BackupFalhou, fazer_backup, ultimo_backup
from radar.core.ciclo import dia_local

DADOS_PADRAO = Path(__file__).resolve().parents[4] / "dados"
INTERVALO = timedelta(days=7)


def _hoje() -> date:
    return dia_local(datetime.now(UTC))


def backup_comando(
    dados_dir: Annotated[Path | None, typer.Option(help="Pasta dos dados.")] = None,
    agora: Annotated[bool, typer.Option("--agora", help="Faz mesmo com um recente.")] = False,
) -> None:
    """Copia o banco para dados/backups/, uma vez por semana (sem os mapas, que são públicos)."""
    try:
        ambiente = carregar_ambiente()
        pasta = (dados_dir or ambiente.dados_dir or DADOS_PADRAO) / "backups"
        hoje, ultimo = _hoje(), ultimo_backup(pasta)
        if not agora and ultimo is not None and hoje - ultimo < INTERVALO:
            typer.echo(f"Nada a fazer: o último backup é de {ultimo:%d/%m/%Y}.")
            return
        arquivo = fazer_backup(ambiente.database_url, pasta, hoje, ambiente.pg_dump_comando)
    except (AmbienteInvalido, BackupFalhou, OSError) as erro:
        typer.echo(f"erro: {erro}", err=True)
        raise typer.Exit(code=1) from erro
    tamanho = arquivo.stat().st_size / 1_000_000
    typer.echo(f"Backup gravado em {arquivo} ({tamanho:.1f} MB).")
