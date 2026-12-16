"""Comandos dos mapas públicos e da nota de localização (`radar mapas ...`)."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError, SQLAlchemyError

from radar.adapters.ambiente import AmbienteInvalido, carregar_ambiente
from radar.adapters.banco.conexao import criar_engine, criar_fabrica
from radar.adapters.mapas.carga import NOMES_FONTES, PREFIXO_IPEA
from radar.adapters.mapas.consultas import versao_mapas
from radar.adapters.mapas.conversao import ConversaoFalhou
from radar.adapters.mapas.download import (
    FONTES,
    StatusDownloadMapa,
    baixar_fontes,
    criar_cliente_mapas,
    falhou,
)
from radar.adapters.mapas.referencias import ReferenciasInvalidas, ler_referencias
from radar.core.localizacao import (
    ATRIBUICAO_MAPAS,
    AvaliacaoLocalizacao,
    Opiniao,
    PrecisaoEndereco,
    avaliar_localizacao,
    conferir_calibracao,
    texto_precisao,
)
from radar.core.resumo import AVISO_TRIAGEM
from radar.servicos.localizacao import ResumoLocalizacao, localizar, medir_endereco
from radar.servicos.mapas import ArquivoDeMapaAusente, carregar_mapas

RAIZ_BACKEND = Path(__file__).resolve().parents[3]
DADOS_PADRAO = RAIZ_BACKEND.parent / "dados"
REFERENCIAS_PADRAO = DADOS_PADRAO / "localizacao" / "referencias.toml"
MENSAGEM_BANCO = "Não consegui falar com o banco. Ele está no ar (docker compose up -d)?"
# A carga agrupa milhões de endereços numa consulta só: o timeout padrão (5 s) cortaria.
TIMEOUT_CARGA_S = 60 * 60
SEM_MAPAS = "Mapas não carregados: rode `radar mapas baixar` e `radar mapas carregar`."

mapas_app = typer.Typer(no_args_is_help=True, help="Mapas públicos e nota de localização.")


def _falhar(mensagem: str) -> typer.Exit:
    typer.echo(f"Erro: {mensagem}", err=True)
    return typer.Exit(code=1)


@contextmanager
def _erros() -> Iterator[None]:
    try:
        yield
    except (AmbienteInvalido, ReferenciasInvalidas, ConversaoFalhou, ArquivoDeMapaAusente) as erro:
        raise _falhar(str(erro)) from erro
    except (InterfaceError, OperationalError) as erro:
        raise _falhar(MENSAGEM_BANCO) from erro
    except DBAPIError as erro:
        # O banco respondeu, mas recusou: o motivo ajuda mais que "não consegui falar".
        raise _falhar(f"O banco recusou a carga: {_motivo_do_banco(erro)}") from erro
    except SQLAlchemyError as erro:
        raise _falhar(MENSAGEM_BANCO) from erro


def _motivo_do_banco(erro: DBAPIError) -> str:
    """Mensagem e detalhe do Postgres (o pg8000 os traz num dicionário, em M e D)."""
    bruto = erro.orig.args[0] if erro.orig is not None and erro.orig.args else erro.orig
    if isinstance(bruto, dict):
        return " ".join(str(bruto[chave]) for chave in ("M", "D") if bruto.get(chave))
    return str(bruto)


# As referências ainda não têm UF; o RS é o único estado com mapas hoje.
UF_REFERENCIAS = "RS"


def _pontos(valor: int) -> str:
    return f"{valor:+d}" if valor else "0"


def linhas_da_avaliacao(nome: str, avaliacao: AvaliacaoLocalizacao) -> list[str]:
    """O detalhe aberto da nota: cada sinal com o número medido e os pontos."""
    if avaliacao.nota is None:
        return [f"{nome}: sem nota", f"  {texto_precisao(avaliacao)}"]
    rotulos = [f"nota {avaliacao.nota}"]
    if avaliacao.fraca:
        rotulos.append("localização fraca")
    if avaliacao.parcial:
        rotulos.append("nota parcial")
    linhas = [f"{nome}: {', '.join(rotulos)}"]
    linhas += [f"  {_pontos(p.pontos):>3}  {p.texto}" for p in avaliacao.parcelas]
    linhas.append(f"  {texto_precisao(avaliacao)}")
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
                                conexao,
                                UF_REFERENCIAS,
                                lugar.cidade,
                                lugar.bairro,
                                lugar.endereco,
                                lugar.ponto,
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


_POR_PRECISAO = {
    PrecisaoEndereco.NUMERO: ("pelo número", "pelo número"),
    PrecisaoEndereco.NUMERO_VIZINHO: ("pelo número vizinho", "pelo número vizinho"),
    PrecisaoEndereco.RUA: ("pela rua", "pela rua"),
    PrecisaoEndereco.NAO_ACHADO: ("não achado", "não achados"),
}


def _quantos(n: int, singular: str, plural: str) -> str:
    return f"{n:,}".replace(",", ".") + f" {singular if n == 1 else plural}"


def texto_resumo_localizacao(resumo: ResumoLocalizacao) -> str:
    if resumo.faltam_fontes:
        return (
            f"Localização: faltam os mapas ({', '.join(resumo.faltam_fontes)}): "
            "rode `radar mapas baixar` e `radar mapas carregar`."
        )
    partes = [
        _quantos(resumo.por_precisao[p], *_POR_PRECISAO[p])
        for p in PrecisaoEndereco
        if resumo.por_precisao.get(p)
    ]
    medidos = _quantos(resumo.medidos, "medido", "medidos")
    detalhe = f" ({', '.join(partes)})" if partes else ""
    ja = _quantos(resumo.ja_medidos, "já medido", "já medidos")
    return f"Localização: {medidos}{detalhe}; {ja}."


def localizar_comando(
    todos: Annotated[
        bool, typer.Option("--todos", help="Mede de novo até quem já foi medido.")
    ] = False,
) -> None:
    """Mede nos mapas a localização dos imóveis da lista (só os novos ou que mudaram)."""
    with _erros():
        fabrica = criar_fabrica(criar_engine(carregar_ambiente().database_url))
        resumo = localizar(fabrica, datetime.now(UTC), todos=todos)
    typer.echo(texto_resumo_localizacao(resumo))


_COM_COPIA = (StatusDownloadMapa.COPIA, StatusDownloadMapa.CONTINUA_COPIA)


@mapas_app.command("baixar")
def baixar(
    dados_dir: Annotated[Path, typer.Option(help="Pasta dos dados coletados.")] = DADOS_PADRAO,
) -> None:
    """Baixa os mapas públicos (IBGE, UFRGS, OpenStreetMap; IPEA se o IBGE não responde)."""
    pasta = dados_dir / "mapas"
    typer.echo(
        f"Vou baixar cerca de 1 GB de mapas públicos para {pasta}, um arquivo por vez "
        "(o que já está baixado fica)."
    )
    with criar_cliente_mapas() as cliente:
        resultado = baixar_fontes(cliente, pasta, datetime.now(UTC), FONTES)
    for fonte, status, mensagem in resultado:
        typer.echo(f"{fonte.nome}: {status.value} ({mensagem or fonte.arquivo})")
    if any(s in _COM_COPIA for _, s, _ in resultado):
        typer.echo(
            "Usei cópias do IPEA porque o IBGE não respondeu. Quando o IBGE volta, "
            "`radar mapas baixar` troca as cópias pelos originais (rode `radar mapas carregar` "
            "depois)."
        )
    if falhou(resultado):
        raise typer.Exit(code=1)


@mapas_app.command("carregar")
def carregar(
    so: Annotated[
        list[str] | None,
        typer.Option(help=f"Só esta fonte (pode repetir): {', '.join(NOMES_FONTES)}."),
    ] = None,
    dados_dir: Annotated[Path, typer.Option(help="Pasta dos dados coletados.")] = DADOS_PADRAO,
) -> None:
    """Converte os mapas baixados (no container do GDAL) e grava no banco (schema mapas)."""
    desconhecidas = [f for f in so or [] if f not in NOMES_FONTES]
    if desconhecidas:
        raise _falhar(
            f"fonte desconhecida: {', '.join(desconhecidas)}. Use {', '.join(NOMES_FONTES)}."
        )
    with _erros():
        ambiente = carregar_ambiente()
        engine = criar_engine(ambiente.database_url, timeout_s=TIMEOUT_CARGA_S)
        try:
            linhas = carregar_mapas(
                engine,
                dados_dir / "mapas",
                datetime.now(UTC),
                comando=ambiente.gdal_comando,
                so=so or [],
            )
        finally:
            engine.dispose()
    for fonte, carregada in linhas.items():
        typer.echo(
            f"{fonte}: {_quantos(carregada.linhas, 'linha', 'linhas')} ({carregada.arquivo})"
        )
    if any(PREFIXO_IPEA in c.arquivo for c in linhas.values()):
        typer.echo(
            "Algumas fontes vieram da cópia do IPEA (o IBGE não respondeu). Os endereços da cópia "
            "têm precisão reduzida, e a nota avisa disso."
        )
    typer.echo("Mapas carregados. Rode `radar localizar` para medir os imóveis com os mapas novos.")
