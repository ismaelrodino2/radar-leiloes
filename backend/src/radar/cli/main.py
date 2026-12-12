from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from radar.adapters.configuracao import ConfiguracaoInvalida, carregar_configuracao
from radar.adapters.csv_caixa import CsvInvalido, ler_csv_caixa
from radar.adapters.download_caixa import ErroDownload, baixar_csv_caixa, criar_cliente
from radar.cli.formato import formatar_percentual, formatar_reais
from radar.core.funil import MotivoReprovacao, ResultadoEtapa1, aplicar_etapa1
from radar.core.imovel import Modalidade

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


@app.command()
def funil(
    arquivo: Annotated[
        Path | None, typer.Option(help="CSV já baixado; com ele, não acessa a rede.")
    ] = None,
    config: Annotated[Path, typer.Option(help="TOML com preferências e custos.")] = CONFIG_PADRAO,
    dados_dir: Annotated[Path, typer.Option(help="Pasta dos dados coletados.")] = DADOS_PADRAO,
) -> None:
    """Baixa o CSV da Caixa (RS), aplica a etapa 1 do funil e lista quem passa."""
    try:
        preferencias, custos = carregar_configuracao(config)
        if arquivo is None:
            with criar_cliente() as cliente:
                arquivo = baixar_csv_caixa(cliente, dados_dir / "caixa" / "Lista_imoveis_RS.csv")
    except (ConfiguracaoInvalida, ErroDownload) as erro:
        raise _falhar(str(erro)) from erro

    try:
        leitura = ler_csv_caixa(arquivo.read_bytes())
    except CsvInvalido as erro:
        raise _falhar(str(erro)) from erro
    except OSError as erro:
        motivo = erro.strerror or type(erro).__name__
        raise _falhar(f"{arquivo}: não foi possível ler o arquivo ({motivo})") from erro

    resultados = aplicar_etapa1(leitura.imoveis, preferencias, custos)
    aprovados = [r for r in resultados if r.passou]
    console = Console()

    if aprovados:
        console.print(_montar_tabela(aprovados, leitura.data_geracao or "data desconhecida"))
    else:
        console.print("Nenhum imóvel passa com as preferências atuais.")
    console.print(f"{len(aprovados)} de {len(resultados)} imóveis passam na etapa 1.")
    if leitura.ignoradas:
        console.print(f"{leitura.ignoradas} linhas do CSV ignoradas (formato inesperado).")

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
