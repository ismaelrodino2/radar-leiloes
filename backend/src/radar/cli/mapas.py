"""Comandos dos mapas públicos e da nota de localização (`radar mapas ...`)."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy.exc import SQLAlchemyError

from radar.adapters.ambiente import AmbienteInvalido, carregar_ambiente
from radar.adapters.banco.conexao import criar_engine
from radar.adapters.mapas.consultas import versao_mapas
from radar.adapters.mapas.referencias import ReferenciasInvalidas, ler_referencias
from radar.core.localizacao import (
    ATRIBUICAO_MAPAS,
    TEXTO_PRECISAO,
    AvaliacaoLocalizacao,
    Opiniao,
    avaliar_localizacao,
    conferir_calibracao,
)
from radar.core.resumo import AVISO_TRIAGEM
from radar.servicos.localizacao import medir_endereco

RAIZ_BACKEND = Path(__file__).resolve().parents[3]
DADOS_PADRAO = RAIZ_BACKEND.parent / "dados"
REFERENCIAS_PADRAO = DADOS_PADRAO / "localizacao" / "referencias.toml"
MENSAGEM_BANCO = "Não consegui falar com o banco. Ele está no ar (docker compose up -d)?"
SEM_MAPAS = "Mapas não carregados: rode `radar mapas baixar` e `radar mapas carregar`."

mapas_app = typer.Typer(no_args_is_help=True, help="Mapas públicos e nota de localização.")


def _falhar(mensagem: str) -> typer.Exit:
    typer.echo(f"Erro: {mensagem}", err=True)
    return typer.Exit(code=1)


@contextmanager
def _erros() -> Iterator[None]:
    try:
        yield
    except (AmbienteInvalido, ReferenciasInvalidas) as erro:
        raise _falhar(str(erro)) from erro
    except SQLAlchemyError as erro:
        raise _falhar(MENSAGEM_BANCO) from erro


def _pontos(valor: int) -> str:
    return f"{valor:+d}" if valor else "0"


def linhas_da_avaliacao(nome: str, avaliacao: AvaliacaoLocalizacao) -> list[str]:
    """O detalhe aberto da nota: cada sinal com o número medido e os pontos."""
    if avaliacao.nota is None:
        return [f"{nome}: sem nota", f"  {TEXTO_PRECISAO[avaliacao.precisao]}"]
    rotulos = [f"nota {avaliacao.nota}"]
    if avaliacao.fraca:
        rotulos.append("localização fraca")
    if avaliacao.parcial:
        rotulos.append("nota parcial")
    linhas = [f"{nome}: {', '.join(rotulos)}"]
    linhas += [f"  {_pontos(p.pontos):>3}  {p.texto}" for p in avaliacao.parcelas]
    linhas.append(f"  {TEXTO_PRECISAO[avaliacao.precisao]}")
    return linhas


@mapas_app.command("calibrar")
def calibrar(
    arquivo: Annotated[
        Path, typer.Option(help="TOML com os lugares de referência.")
    ] = REFERENCIAS_PADRAO,
) -> None:
    """Mostra a nota dos lugares de referência e diz se ela separa os bons dos ruins."""
    with _erros():
        lugares = ler_referencias(arquivo)
        engine = criar_engine(carregar_ambiente().database_url)
        try:
            with engine.connect() as conexao:
                if versao_mapas(conexao) is None:
                    raise _falhar(SEM_MAPAS)
                avaliados: list[tuple[str, Opiniao, AvaliacaoLocalizacao]] = [
                    (
                        lugar.nome,
                        lugar.opiniao,
                        avaliar_localizacao(
                            medir_endereco(
                                conexao, lugar.cidade, lugar.bairro, lugar.endereco, lugar.ponto
                            )
                        ),
                    )
                    for lugar in lugares
                ]
        finally:
            engine.dispose()
    for nome, opiniao, avaliacao in avaliados:
        typer.echo("\n".join(linhas_da_avaliacao(f"{nome} ({opiniao.value})", avaliacao)))
        typer.echo()
    problemas = conferir_calibracao(avaliados)
    if problemas:
        typer.echo("A nota ainda não separa os lugares:")
        typer.echo("\n".join(f"- {p}" for p in problemas))
    else:
        typer.echo("Calibração ok: todo bom ficou acima de todo ruim, e nenhum bom ficou fraco.")
    typer.echo(ATRIBUICAO_MAPAS)
    typer.echo(AVISO_TRIAGEM)
