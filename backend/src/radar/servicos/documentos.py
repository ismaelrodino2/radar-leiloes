"""Baixa as matrículas dos imóveis que passam na etapa 1 e guarda cada tentativa."""

import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

import httpx
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_documento,
    imoveis_ativos,
    ler_configuracao,
    ultimos_documentos,
)
from radar.adapters.documentos_caixa import DocumentoIndisponivel, baixar_pdf
from radar.adapters.download_caixa import ErroDownload
from radar.core.documentos import (
    RegistroDocumento,
    StatusDocumento,
    TipoDocumento,
    precisa_baixar,
    url_matricula,
)
from radar.core.funil import aplicar_etapa1
from radar.core.imovel import Imovel

PASTA_MATRICULAS = Path("caixa") / "matriculas"


@dataclass(frozen=True)
class ResumoDocumentos:
    baixados: int
    indisponiveis: int
    erros: int
    pendentes: int
    parou_por_bloqueio: bool


def _bloqueio(erro: ErroDownload) -> bool:
    return erro.status_http is not None and 300 <= erro.status_http < 400


def _pendentes(fabrica: sessionmaker[Session], agora: datetime) -> list[Imovel]:
    """Quem passa na etapa 1 (sem a regra da matrícula) e precisa de nova tentativa."""
    with fabrica() as sessao:
        configuracao = ler_configuracao(sessao)
        if configuracao is None:
            return []
        ativos = imoveis_ativos(sessao)
        resultados = aplicar_etapa1(
            [ativos[n] for n in sorted(ativos)],
            configuracao.preferencias,
            configuracao.custos,
            configuracao.regras,
        )
        ultimos = ultimos_documentos(sessao, TipoDocumento.MATRICULA)
    passam = sorted((r for r in resultados if r.passou), key=lambda r: r.caixa.total)
    fila: list[Imovel] = []
    for r in passam:
        ultimo = ultimos.get(r.imovel.numero)
        if precisa_baixar(
            ultimo.status if ultimo else None, ultimo.tentado_em if ultimo else None, agora
        ):
            fila.append(r.imovel)
    return fila


def baixar_matriculas_pendentes(
    fabrica: sessionmaker[Session],
    cliente: httpx.Client,
    dados_dir: Path,
    agora: datetime,
    limite: int = 20,
    pausa_s: float = 5.0,
    dormir: Callable[[float], None] = time.sleep,
) -> ResumoDocumentos:
    fila = _pendentes(fabrica, agora)
    baixados = indisponiveis = erros = 0
    parou = False
    for posicao, imovel in enumerate(fila[:limite]):
        if posicao > 0:
            dormir(pausa_s)
        url = url_matricula(imovel.uf, imovel.numero)
        relativo = PASTA_MATRICULAS / f"{imovel.numero}.pdf"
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
            if _bloqueio(erro):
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
