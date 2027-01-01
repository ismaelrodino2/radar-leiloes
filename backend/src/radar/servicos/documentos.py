"""Baixa matrículas (dos imóveis que passam na etapa 1) e editais (de quem a extensão visitou)."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    edital_baixado_do_codigo,
    gravar_documento,
    houve_redirecionamento_de_edital,
    imoveis_ativos,
    ler_configuracao,
    ultimo_documento,
    ultimos_documentos,
)
from radar.adapters.documentos_caixa import DocumentoIndisponivel, baixar_pdf
from radar.adapters.download_caixa import ErroDownload
from radar.adapters.mega.leitor import HOST_ARQUIVOS
from radar.adapters.pdf_texto import PdfIlegivel, extrair_texto_pdf
from radar.core.documentos import (
    RegistroDocumento,
    StatusDocumento,
    TipoDocumento,
    precisa_baixar,
    url_edital,
    url_matricula,
)
from radar.core.edital import ler_edital
from radar.core.funil import aplicar_etapa1
from radar.core.imovel import FonteImovel, Imovel
from radar.servicos.avaliacao import dados_de_localizacao

PASTA_MATRICULAS = Path("caixa") / "matriculas"
_PASTAS_DE_MATRICULAS = {
    FonteImovel.CAIXA: PASTA_MATRICULAS,
    FonteImovel.MEGA: Path("mega") / "matriculas",
}
# Além do redirecionamento, que já vale para a Caixa: "proibido" e "pedidos demais" do Mega.
_STATUS_DE_RECUSA = frozenset({403, 429})
PASTA_EDITAIS = Path("caixa") / "editais"
# O código sai de um link da página e vira nome de arquivo e parte da URL: só letras e dígitos.
_CODIGO_EDITAL = re.compile(r"[A-Za-z0-9]{1,40}")
# Depois de um redirecionamento (3xx) num edital, nenhum edital é pedido por este tempo.
_PAUSA_APOS_REDIRECIONAMENTO = timedelta(hours=24)


@dataclass(frozen=True)
class ResumoDocumentos:
    baixados: int
    indisponiveis: int
    erros: int
    pendentes: int
    parou_por_bloqueio: bool


def _bloqueio(erro: ErroDownload) -> bool:
    return erro.status_http is not None and 300 <= erro.status_http < 400


def url_da_matricula(imovel: Imovel) -> str | None:
    """Na Caixa, montada com o número; no Mega, o link da página do lote, só do site dele."""
    if imovel.fonte is FonteImovel.CAIXA:
        return url_matricula(imovel.uf, imovel.numero)
    link = imovel.lote.link_matricula if imovel.lote is not None else None
    if link is None or not link.startswith(f"https://{HOST_ARQUIVOS}/"):
        return None
    return link


def _pendentes(
    fabrica: sessionmaker[Session], agora: datetime, fonte: FonteImovel
) -> list[tuple[Imovel, str]]:
    """Quem passa na etapa 1 (sem a regra da matrícula) e precisa de nova tentativa, com a URL."""
    with fabrica() as sessao:
        configuracao = ler_configuracao(sessao)
        if configuracao is None:
            return []
        ativos = imoveis_ativos(sessao, fonte=fonte)
        imoveis = [ativos[n] for n in sorted(ativos)]
        resultados = aplicar_etapa1(
            imoveis,
            configuracao.preferencias,
            configuracao.custos,
            configuracao.regras,
            # Sem a regra da matrícula, mas com a localização: matrícula de lugar evitado não
            # é baixada.
            localizacao=dados_de_localizacao(sessao, configuracao, imoveis),
        )
        ultimos = ultimos_documentos(sessao, TipoDocumento.MATRICULA)
    passam = sorted((r for r in resultados if r.passou), key=lambda r: r.caixa.total)
    fila: list[tuple[Imovel, str]] = []
    for r in passam:
        ultimo = ultimos.get(r.imovel.numero)
        url = url_da_matricula(r.imovel)
        if url is not None and precisa_baixar(
            ultimo.status if ultimo else None, ultimo.tentado_em if ultimo else None, agora
        ):
            fila.append((r.imovel, url))
    return fila


def baixar_matriculas_pendentes(
    fabrica: sessionmaker[Session],
    cliente: httpx.Client,
    dados_dir: Path,
    agora: datetime,
    limite: int = 20,
    pausa_s: float = 5.0,
    dormir: Callable[[float], None] = time.sleep,
    pausa_inicial: bool = False,
    fonte: FonteImovel = FonteImovel.CAIXA,
) -> ResumoDocumentos:
    """Baixa as matrículas de quem passa na etapa 1, com pausa entre os pedidos.

    `pausa_inicial` espera também antes do primeiro pedido: para quando a Caixa acabou de
    responder a outro pedido (o download do CSV), pois pedidos colados já levaram um 302.
    """
    fila = _pendentes(fabrica, agora, fonte)
    baixados = indisponiveis = erros = 0
    parou = False
    for posicao, (imovel, url) in enumerate(fila[:limite]):
        if posicao > 0 or pausa_inicial:
            dormir(pausa_s)
        relativo = _PASTAS_DE_MATRICULAS[fonte] / f"{imovel.numero}.pdf"
        base = RegistroDocumento(
            numero=imovel.numero,
            tipo=TipoDocumento.MATRICULA,
            url=url,
            status=StatusDocumento.BAIXADO,
            tentado_em=agora,
        )
        try:
            tamanho = baixar_pdf(cliente, url, dados_dir / relativo)
        except DocumentoIndisponivel:
            registro = replace(base, status=StatusDocumento.INDISPONIVEL, status_http=404)
            indisponiveis += 1
        except ErroDownload as erro:
            if _bloqueio(erro) or (
                fonte is FonteImovel.MEGA and erro.status_http in _STATUS_DE_RECUSA
            ):
                parou = True
                break
            registro = replace(
                base, status=StatusDocumento.ERRO, status_http=erro.status_http, erro=str(erro)
            )
            erros += 1
        else:
            registro = replace(
                base,
                status_http=200,
                arquivo=relativo.as_posix(),
                tamanho=tamanho,
            )
            baixados += 1
        with fabrica.begin() as sessao:
            gravar_documento(sessao, registro)
    tentados = baixados + indisponiveis + erros
    return ResumoDocumentos(baixados, indisponiveis, erros, len(fila) - tentados, parou)


def baixar_edital(
    fabrica: sessionmaker[Session],
    cliente: httpx.Client,
    dados_dir: Path,
    numero: str,
    codigo: str,
    agora: datetime,
) -> StatusDocumento:
    """Baixa o edital de `codigo`, lê o texto e as datas e guarda a tentativa.

    Se a última tentativa do imóvel foi para o mesmo código e não precisa de nova tentativa
    (baixado, ou erro/indisponível recente), não faz pedido e devolve o status que já existe.
    Um edital já baixado para outro imóvel (mesmo código, arquivo ainda na pasta) é reaproveitado
    sem pedido: o imóvel ganha uma linha `baixado` com o mesmo arquivo, texto e dados. Se algum
    pedido de edital levou um redirecionamento (3xx) nas últimas 24 h, nada é pedido: o imóvel
    ganha uma linha `erro` ("pausado") que só volta depois de 24 h. Código fora do padrão não
    gera pedido. Toda falha vira uma linha `erro`: nunca levanta.
    """
    valido = _CODIGO_EDITAL.fullmatch(codigo) is not None
    guardado = codigo[:40] or None  # a coluna `codigo` tem 40 caracteres
    with fabrica() as sessao:
        ultimo = ultimo_documento(sessao, numero, TipoDocumento.EDITAL)
    if (
        ultimo is not None
        and ultimo.codigo == guardado
        and not precisa_baixar(ultimo.status, ultimo.tentado_em, agora)
    ):
        return ultimo.status
    if not valido:
        return _gravar_edital(
            fabrica,
            RegistroDocumento(
                numero=numero,
                tipo=TipoDocumento.EDITAL,
                url="",
                status=StatusDocumento.ERRO,
                tentado_em=agora,
                codigo=guardado,
                erro="código do edital fora do padrão (só letras e dígitos, até 40 caracteres)",
            ),
        )

    url = url_edital(codigo)
    with fabrica() as sessao:
        existente = edital_baixado_do_codigo(sessao, codigo)
        bloqueado = houve_redirecionamento_de_edital(sessao, agora - _PAUSA_APOS_REDIRECIONAMENTO)
    if existente is not None and existente.arquivo and (dados_dir / existente.arquivo).exists():
        return _gravar_edital(
            fabrica, replace(existente, numero=numero, tentado_em=agora, status_http=200)
        )
    if bloqueado:
        return _gravar_edital(
            fabrica,
            RegistroDocumento(
                numero=numero,
                tipo=TipoDocumento.EDITAL,
                url=url,
                status=StatusDocumento.ERRO,
                tentado_em=agora,
                codigo=codigo,
                erro="pausado: possível bloqueio anti-robô num pedido de edital nas últimas 24 h",
            ),
        )
    relativo = PASTA_EDITAIS / f"{codigo}.pdf"
    base = RegistroDocumento(
        numero=numero,
        tipo=TipoDocumento.EDITAL,
        url=url,
        status=StatusDocumento.BAIXADO,
        tentado_em=agora,
        codigo=codigo,
    )
    try:
        tamanho = baixar_pdf(cliente, url, dados_dir / relativo)
    except DocumentoIndisponivel:
        registro = replace(base, status=StatusDocumento.INDISPONIVEL, status_http=404)
    except ErroDownload as erro:
        registro = replace(
            base, status=StatusDocumento.ERRO, status_http=erro.status_http, erro=str(erro)
        )
    else:
        registro = replace(base, status_http=200, arquivo=relativo.as_posix(), tamanho=tamanho)
        try:
            texto = extrair_texto_pdf(dados_dir / relativo)
        except PdfIlegivel as erro:
            registro = replace(registro, status=StatusDocumento.ERRO, erro=str(erro))
        else:
            registro = replace(
                registro,
                # O Postgres não aceita o caractere NUL em texto.
                texto=texto.replace("\x00", ""),
                dados=ler_edital(texto).para_json(),
            )
    return _gravar_edital(fabrica, registro)


def _gravar_edital(fabrica: sessionmaker[Session], registro: RegistroDocumento) -> StatusDocumento:
    with fabrica.begin() as sessao:
        gravar_documento(sessao, registro)
    return registro.status


def caminho_da_matricula(sessao: Session, dados_dir: Path, numero: str) -> Path | None:
    """O PDF da matrícula já baixado, se o arquivo guardado existe e fica dentro de `dados_dir`.

    Só vale o caminho que o banco guarda para esse número; um caminho que sai da pasta (`..` ou
    absoluto) é recusado.
    """
    registro = ultimo_documento(sessao, numero, TipoDocumento.MATRICULA, so_baixado=True)
    if registro is None or not registro.arquivo:
        return None
    return caminho_seguro(dados_dir, registro.arquivo)


def caminho_seguro(dados_dir: Path, arquivo: str) -> Path | None:
    """O arquivo guardado, se existe e fica dentro de `dados_dir` (recusa `..` e absoluto)."""
    raiz = dados_dir.resolve()
    try:
        caminho = (raiz / arquivo).resolve()
    except (OSError, ValueError):
        return None
    if not caminho.is_relative_to(raiz) or not caminho.is_file():
        return None
    return caminho
