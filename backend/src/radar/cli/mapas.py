"""Comandos dos mapas públicos e da nota de localização (`radar mapas ...`)."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import Connection
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.ambiente import Ambiente, AmbienteInvalido, carregar_ambiente
from radar.adapters.banco.conexao import criar_engine, criar_fabrica
from radar.adapters.banco.repositorio import ler_configuracao
from radar.adapters.mapas.carga import NOMES_FONTES, PREFIXO_IPEA
from radar.adapters.mapas.consultas import versao_mapas
from radar.adapters.mapas.conversao import ConversaoFalhou
from radar.adapters.mapas.download import (
    StatusDownloadMapa,
    baixar_fontes,
    criar_cliente_mapas,
    falhou,
    fontes_para,
)
from radar.adapters.mapas.referencias import Referencia, ReferenciasInvalidas, ler_referencias
from radar.adapters.nominatim import GeocoderFalhou, Nominatim, criar_cliente_nominatim
from radar.core.localizacao import (
    ATRIBUICAO_MAPAS,
    AvaliacaoLocalizacao,
    Medicao,
    Opiniao,
    PrecisaoEndereco,
    avaliar_localizacao,
    conferir_calibracao,
    texto_precisao,
)
from radar.core.municipios import UFS
from radar.core.resumo import AVISO_TRIAGEM
from radar.servicos.localizacao import (
    NAO_ACHADO,
    Geocodificador,
    ResumoLocalizacao,
    localizar,
    medir_endereco,
)
from radar.servicos.mapas import ArquivoDeMapaAusente, carregar_mapas

RAIZ_BACKEND = Path(__file__).resolve().parents[3]
DADOS_PADRAO = RAIZ_BACKEND.parent / "dados"
REFERENCIAS_PADRAO = DADOS_PADRAO / "localizacao" / "referencias.toml"
MENSAGEM_BANCO = "Não consegui falar com o banco. Ele está no ar (docker compose up -d)?"
# A carga agrupa milhões de endereços numa consulta só: o timeout padrão (5 s) cortaria.
TIMEOUT_CARGA_S = 60 * 60
SEM_MAPAS = "Mapas não carregados: rode `radar mapas baixar` e `radar mapas carregar`."
SEM_ESTADOS = "Nenhum estado escolhido: rode `radar configurar` antes (ou passe --uf)."
# Depois da coleta (e no ciclo diário), no máximo tantos endereços novos vão ao Nominatim: a
# 1,1 s cada, uns 6 minutos. O resto fica para a próxima rodada ou para `radar localizar`.
LIMITE_CONSULTAS_COLETA = 300
# A rodada na nuvem é cortada aos 30 minutos, e o e-mail vem depois da localização.
PRAZO_LOCALIZACAO_COLETA = timedelta(minutes=10)
OPCAO_UF = typer.Option(
    "--uf", help="Só este estado (sigla; pode repetir). Sem ela, os estados da configuração."
)

mapas_app = typer.Typer(no_args_is_help=True, help="Mapas públicos e nota de localização.")


def _falhar(mensagem: str) -> typer.Exit:
    typer.echo(f"Erro: {mensagem}", err=True)
    return typer.Exit(code=1)


@contextmanager
def _erros() -> Iterator[None]:
    try:
        yield
    except (
        AmbienteInvalido,
        ReferenciasInvalidas,
        ConversaoFalhou,
        ArquivoDeMapaAusente,
        GeocoderFalhou,
    ) as erro:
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


# As referências do usuário ainda não têm UF: são lugares do RS.
UF_REFERENCIAS = "RS"


def criar_geocodificador(ambiente: Ambiente) -> Nominatim:
    """O Nominatim da URL configurada (`RADAR_NOMINATIM_URL`); os testes trocam por um dublê."""
    return Nominatim(criar_cliente_nominatim(), ambiente.nominatim_url)


def localizar_com_geocodificador(
    fabrica: sessionmaker[Session],
    agora: datetime,
    ambiente: Ambiente,
    todos: bool = False,
    limite_consultas: int | None = None,
    prazo: timedelta | None = None,
) -> ResumoLocalizacao:
    with criar_geocodificador(ambiente) as geocodificador:
        return localizar(fabrica, agora, todos, geocodificador, limite_consultas, prazo)


def _estados(engine_url: str, escolhidos: list[str] | None) -> list[str]:
    """Os estados pedidos com --uf, ou os da configuração gravada."""
    if escolhidos:
        siglas = [uf.upper() for uf in escolhidos]
        desconhecidas = [uf for uf in siglas if uf not in UFS]
        if desconhecidas:
            raise _falhar(f"estado desconhecido: {', '.join(desconhecidas)}.")
        return list(dict.fromkeys(siglas))
    engine = criar_engine(engine_url)
    try:
        with criar_fabrica(engine)() as sessao:
            configuracao = ler_configuracao(sessao)
    finally:
        engine.dispose()
    ufs = sorted(configuracao.preferencias.estados) if configuracao else []
    if not ufs:
        raise _falhar(SEM_ESTADOS)
    return ufs


def _medir_referencia(
    conexao: Connection, lugar: Referencia, geocodificador: Geocodificador
) -> Medicao | None:
    return medir_endereco(
        conexao,
        UF_REFERENCIAS,
        lugar.cidade,
        lugar.bairro,
        lugar.endereco,
        lugar.ponto,
        geocodificador,
        datetime.now(UTC),
    )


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
        ambiente = carregar_ambiente()
        engine = criar_engine(ambiente.database_url)
        try:
            with engine.begin() as conexao, criar_geocodificador(ambiente) as geocodificador:
                if versao_mapas(conexao) is None:
                    raise _falhar(SEM_MAPAS)
                avaliados: list[tuple[str, Opiniao, AvaliacaoLocalizacao]] = [
                    (
                        lugar.nome,
                        lugar.opiniao,
                        avaliar_localizacao(
                            _medir_referencia(conexao, lugar, geocodificador) or NAO_ACHADO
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
    texto = f"Localização: {medidos}{detalhe}; {ja}."
    if resumo.longe:
        texto += f" {_quantos(resumo.longe, 'imóvel', 'imóveis')} longe do que você procura, "
        texto += "sem procurar no mapa."
    if resumo.pendentes:
        faltam = _quantos(resumo.pendentes, "endereço ficou", "endereços ficaram")
        texto += f" {faltam} para a próxima rodada ({resumo.aviso})."
    return texto


def localizar_comando(
    todos: Annotated[
        bool, typer.Option("--todos", help="Mede de novo até quem já foi medido.")
    ] = False,
) -> None:
    """Acha o ponto dos imóveis no Nominatim e mede os mapas em volta (só os novos ou que mudaram).

    O Nominatim público aceita 1 consulta por segundo: a primeira vez leva tempo (cada endereço
    é consultado uma vez e fica guardado).
    """
    with _erros():
        ambiente = carregar_ambiente()
        fabrica = criar_fabrica(criar_engine(ambiente.database_url))
        resumo = localizar_com_geocodificador(fabrica, datetime.now(UTC), ambiente, todos)
    typer.echo(texto_resumo_localizacao(resumo))


_COM_COPIA = (StatusDownloadMapa.COPIA, StatusDownloadMapa.CONTINUA_COPIA)


@mapas_app.command("baixar")
def baixar(
    uf: Annotated[list[str] | None, OPCAO_UF] = None,
    dados_dir: Annotated[Path, typer.Option(help="Pasta dos dados coletados.")] = DADOS_PADRAO,
) -> None:
    """Baixa os mapas públicos dos estados (IBGE, UFRGS, OpenStreetMap; IPEA se o IBGE falha)."""
    with _erros():
        ufs = _estados(carregar_ambiente().database_url, uf)
    pasta = dados_dir / "mapas"
    typer.echo(
        f"Vou baixar os mapas públicos de {', '.join(ufs)} para {pasta}, um arquivo por vez "
        "(algumas centenas de MB por estado; o que já está baixado fica)."
    )
    with criar_cliente_mapas() as cliente:
        resultado = baixar_fontes(cliente, pasta, datetime.now(UTC), fontes_para(ufs))
    for fonte, status, mensagem in resultado:
        nome = f"{fonte.nome} {fonte.uf}" if fonte.uf else fonte.nome
        typer.echo(f"{nome}: {status.value} ({mensagem or fonte.arquivo})")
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
    uf: Annotated[list[str] | None, OPCAO_UF] = None,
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
        ufs = _estados(ambiente.database_url, uf)
        engine = criar_engine(ambiente.database_url, timeout_s=TIMEOUT_CARGA_S)
        try:
            carga = carregar_mapas(
                engine,
                dados_dir / "mapas",
                datetime.now(UTC),
                ufs,
                comando=ambiente.gdal_comando,
                so=so or [],
            )
        finally:
            engine.dispose()
    for sigla, fontes in carga.carregadas.items():
        for fonte, carregada in fontes.items():
            linhas = _quantos(carregada.linhas, "linha", "linhas")
            typer.echo(f"{sigla} {fonte}: {linhas} ({carregada.arquivo})")
    if any(PREFIXO_IPEA in c.arquivo for f in carga.carregadas.values() for c in f.values()):
        typer.echo("Algumas fontes vieram da cópia do IPEA (o IBGE não respondeu).")
    for sigla, (fonte, erro) in carga.falhas.items():
        typer.echo(f"Erro: {sigla} parou em {fonte}: {_motivo(erro)}", err=True)
    if carga.falhas:
        typer.echo("Os outros estados ficaram carregados; o que falhou manteve a carga anterior.")
        raise typer.Exit(code=1)
    typer.echo("Mapas carregados. Rode `radar localizar` para medir os imóveis com os mapas novos.")


def _motivo(erro: Exception) -> str:
    if isinstance(erro, DBAPIError):
        return f"o banco recusou a carga: {_motivo_do_banco(erro)}"
    return str(erro)
