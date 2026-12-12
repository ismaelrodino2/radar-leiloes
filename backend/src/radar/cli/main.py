from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.ambiente import AmbienteInvalido, carregar_ambiente
from radar.adapters.banco.conexao import criar_engine, criar_fabrica
from radar.adapters.banco.repositorio import imoveis_ativos, ultima_versao
from radar.adapters.configuracao import ConfiguracaoInvalida, carregar_configuracao
from radar.adapters.csv_caixa import CsvInvalido, ler_csv_caixa
from radar.adapters.download_caixa import baixar_csv_caixa, criar_cliente
from radar.cli.formato import (
    ROTULO_RESULTADO,
    formatar_horario,
    formatar_percentual,
    formatar_reais,
)
from radar.core.coleta import OrigemColeta, ResultadoColeta
from radar.core.funil import MotivoReprovacao, ResultadoEtapa1, aplicar_etapa1
from radar.core.imovel import Imovel, Modalidade
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.servicos.coleta import ColetaAdiada, executar_coleta

RAIZ_BACKEND = Path(__file__).resolve().parents[3]
CONFIG_PADRAO = RAIZ_BACKEND / "preferencias.toml"
DADOS_PADRAO = RAIZ_BACKEND.parent / "dados"

app = typer.Typer(no_args_is_help=True)


@app.callback()
def principal() -> None:
    """Radar de imóveis da Caixa (RS)."""


def _falhar(mensagem: str) -> typer.Exit:
    typer.echo(f"Erro: {mensagem}", err=True)
    return typer.Exit(code=1)


def _montar_tabela(aprovados: list[ResultadoEtapa1], data_geracao: str) -> Table:
    tabela = Table(title=f"Imóveis que cabem no caixa (lista gerada em {data_geracao})")
    tabela.add_column("Nº")
    tabela.add_column("Cidade")
    tabela.add_column("Bairro")
    tabela.add_column("Modalidade")
    for titulo in ("Preço", "Desconto", "Caixa necessário", "Sobra"):
        tabela.add_column(titulo, justify="right", no_wrap=True)
    for r in sorted(aprovados, key=lambda r: r.caixa.total):
        im = r.imovel
        preco = formatar_reais(im.preco)
        if im.modalidade == Modalidade.LEILAO_SFI:
            preco += " *"
        tabela.add_row(
            f"[link={im.link}]{escape(im.numero)}[/link]",
            escape(im.cidade),
            escape(im.bairro),
            escape(im.modalidade.value),
            preco,
            formatar_percentual(im.desconto),
            formatar_reais(r.caixa.total),
            formatar_reais(r.sobra),
        )
    return tabela


MENSAGEM_BANCO = (
    "Não consegui usar o banco. Confira se ele está no ar (`docker compose up -d`, "
    "na raiz do repositório) e se as tabelas existem "
    "(`uv run python -m alembic upgrade head`, em backend/)."
)


def _abrir_banco() -> sessionmaker[Session]:
    return criar_fabrica(criar_engine(carregar_ambiente().database_url))


@contextmanager
def _erros_de_banco() -> Iterator[None]:
    try:
        yield
    except AmbienteInvalido as erro:
        raise _falhar(str(erro)) from erro
    except SQLAlchemyError as erro:
        raise _falhar(MENSAGEM_BANCO) from erro


@app.command()
def coletar(
    arquivo: Annotated[
        Path | None, typer.Option(help="CSV já salvo; com ele, não acessa a rede.")
    ] = None,
    dados_dir: Annotated[Path, typer.Option(help="Pasta dos dados coletados.")] = DADOS_PADRAO,
) -> None:
    """Baixa o CSV da Caixa (RS), grava a versão nova no banco e atualiza o histórico."""
    agora = datetime.now(UTC)
    console = Console()
    prefixo = formatar_horario(agora)

    def obter_csv() -> bytes:
        if arquivo is not None:
            return arquivo.read_bytes()
        with criar_cliente() as cliente:
            destino = baixar_csv_caixa(cliente, dados_dir / "caixa" / "Lista_imoveis_RS.csv")
        return destino.read_bytes()

    with _erros_de_banco():
        ambiente = carregar_ambiente()
        fabrica = criar_fabrica(criar_engine(ambiente.database_url))
        try:
            relatorio = executar_coleta(
                fabrica,
                obter_csv,
                OrigemColeta.ARQUIVO if arquivo is not None else OrigemColeta.DOWNLOAD,
                dados_dir,
                agora,
                timedelta(minutes=ambiente.intervalo_minimo_minutos),
            )
        except ColetaAdiada as adiada:
            liberada = adiada.liberada_em.astimezone().strftime("%H:%M")
            console.print(
                f"{prefixo} · download adiado: a última tentativa foi há menos de "
                f"{ambiente.intervalo_minimo_minutos} min; próximo liberado às {liberada}."
            )
            return

    registro = relatorio.registro
    rotulo = ROTULO_RESULTADO[registro.resultado]
    if registro.resultado == ResultadoColeta.NOVA_VERSAO:
        console.print(
            f"{prefixo} · {rotulo} · {registro.entraram} entraram, "
            f"{registro.sairam} saíram, {registro.alterados} mudaram"
        )
    elif registro.resultado == ResultadoColeta.SEM_MUDANCA:
        console.print(f"{prefixo} · {rotulo} (mesmo arquivo da última coleta)")
    else:
        console.print(f"{prefixo} · {rotulo}: {escape(registro.erro or 'erro desconhecido')}")
    if relatorio.ignoradas:
        console.print(f"{relatorio.ignoradas} linhas do CSV ignoradas (formato inesperado).")
    if relatorio.duplicados:
        console.print(
            f"{relatorio.duplicados} números de imóvel repetidos no CSV; ficou a primeira linha."
        )
    if registro.resultado == ResultadoColeta.FALHA:
        raise typer.Exit(code=1)


def _imprimir_funil(
    console: Console,
    imoveis: list[Imovel],
    data_geracao: str | None,
    ignoradas: int,
    preferencias: Preferencias,
    custos: ParametrosCusto,
    config: Path,
) -> None:
    resultados = aplicar_etapa1(imoveis, preferencias, custos)
    aprovados = [r for r in resultados if r.passou]

    if aprovados:
        console.print(_montar_tabela(aprovados, data_geracao or "data desconhecida"))
    else:
        console.print("Nenhum imóvel passa com as preferências atuais.")
    console.print(f"{len(aprovados)} de {len(resultados)} imóveis passam na etapa 1.")
    if ignoradas:
        console.print(f"{ignoradas} linhas do CSV ignoradas (formato inesperado).")

    contagem = Counter(m for r in resultados for m in r.motivos)
    partes = " · ".join(f"{m.value} {contagem[m]}" for m in MotivoReprovacao)
    console.print(f"Reprovados por motivo: {partes}")

    if any(r.imovel.modalidade == Modalidade.LEILAO_SFI for r in aprovados):
        console.print(
            "* Leilão SFI: o preço é o lance mínimo do 2º leilão; o lance final pode ser maior."
        )
    console.print(
        "Caixa necessário = entrada + ITBI + registro + comissão + reserva de 10% da avaliação "
        "para dívidas + 12 meses de manutenção. ITBI, registro, comissão e manutenção são "
        f"parâmetros seus, em {escape(str(config))}."
    )
    console.print("Desconto sobre a avaliação do banco; confira o valor de mercado.")
    console.print("Estudo e triagem, não assessoria jurídica nem financeira.")


@app.command()
def funil(
    arquivo: Annotated[
        Path | None, typer.Option(help="CSV salvo; com ele, não usa o banco nem a rede.")
    ] = None,
    config: Annotated[Path, typer.Option(help="TOML com preferências e custos.")] = CONFIG_PADRAO,
) -> None:
    """Aplica a etapa 1 do funil e lista quem passa (lê do banco, ou de --arquivo)."""
    try:
        preferencias, custos = carregar_configuracao(config)
    except ConfiguracaoInvalida as erro:
        raise _falhar(str(erro)) from erro

    if arquivo is not None:
        try:
            leitura = ler_csv_caixa(arquivo.read_bytes())
        except CsvInvalido as erro:
            raise _falhar(str(erro)) from erro
        except OSError as erro:
            motivo = erro.strerror or type(erro).__name__
            raise _falhar(f"{arquivo}: não foi possível ler o arquivo ({motivo})") from erro
        imoveis, data_geracao, ignoradas = leitura.imoveis, leitura.data_geracao, leitura.ignoradas
    else:
        with _erros_de_banco():
            fabrica = _abrir_banco()
            with fabrica() as sessao:
                versao = ultima_versao(sessao)
                imoveis = list(imoveis_ativos(sessao).values())
        if versao is None:
            raise _falhar(
                "Nenhuma coleta no banco ainda. Rode `uv run python -m radar coletar` primeiro."
            )
        data_geracao, ignoradas = versao.data_geracao, 0

    _imprimir_funil(Console(), imoveis, data_geracao, ignoradas, preferencias, custos, config)
