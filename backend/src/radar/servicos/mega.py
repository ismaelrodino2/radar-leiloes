"""Uma leitura do Mega Leilões: a lista do Santander, os lotes que interessam e a gravação.

Abre só o lote novo que pode interessar (estado, cidade, tipo e lance) e o guardado que mudou de
lance ou de data. O lote guardado fica enquanto estiver no site, mesmo que as preferências mudem.
"""

import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    coletas_da_fonte,
    gravar_nova_versao,
    imoveis_ativos,
    numeros_fora_da_lista,
    registrar_coleta,
)
from radar.adapters.mega.cliente import STATUS_DE_BLOQUEIO, BloqueioMega, ErroMega, url_da_lista
from radar.adapters.mega.leitor import (
    TERRENO,
    ItemLista,
    LoteIncompleto,
    PaginaDesconhecida,
    ler_lista,
    ler_lote,
)
from radar.core.ciclo import dia_local
from radar.core.coleta import (
    OrigemColeta,
    RegistroColeta,
    ResultadoColeta,
    VersaoCsv,
    parece_cortada,
)
from radar.core.configuracao import Configuracao
from radar.core.funil import motivo_de_local
from radar.core.historico import comparar_listas
from radar.core.imovel import FonteImovel, Imovel
from radar.core.lote import lote_encerrado
from radar.core.regras import Regra

PAUSA_S = 3.0
LIMITE_LOTES = 100
# Mais páginas que isso é sinal de erro de leitura, não de lista grande (são 48 lotes em cada).
LIMITE_PAGINAS = 40
# Com menos lotes abertos que isso, falhar em todos pode ser azar, não mudança do site.
LOTES_PARA_DESCONFIAR = 3
# Site parado: cada pedido espera o tempo limite, e a rodada na nuvem tem hora para acabar.
ERROS_SEGUIDOS = 3


class LeituraAdiada(Exception):
    """O Mega já foi lido hoje, ou recusou o acesso hoje; nada foi acessado."""


@dataclass(frozen=True)
class RelatorioMega:
    registros: tuple[RegistroColeta, ...]  # um por estado
    abertos: int = 0
    incompletos: int = 0  # página aberta que não deu para ler
    pendentes: int = 0  # lotes que ficaram para a próxima leitura


@dataclass(frozen=True)
class _Falha:
    texto: str
    status_http: int | None = None


def _conferir_se_pode_ler(
    fabrica: sessionmaker[Session], agora: datetime, uma_vez_por_dia: bool
) -> None:
    with fabrica() as sessao:
        ultimas = coletas_da_fonte(sessao, FonteImovel.MEGA, limite=50)
    de_hoje = [c for c in ultimas if dia_local(c.iniciada_em) == dia_local(agora)]
    if any(c.status_http in STATUS_DE_BLOQUEIO for c in de_hoje):
        raise LeituraAdiada("o Mega recusou o acesso hoje; tento de novo amanhã")
    if uma_vez_por_dia and any(c.resultado is not ResultadoColeta.FALHA for c in de_hoje):
        raise LeituraAdiada("o Mega já foi lido hoje")


def _ler_todas_as_paginas(
    baixar: Callable[[str], str], dormir: Callable[[float], None]
) -> dict[str, ItemLista]:
    """Os lotes de todas as páginas, conferidos contra o total que o próprio site informa."""
    primeira = ler_lista(baixar(url_da_lista(1)))
    itens = {i.numero: i for i in primeira.itens}
    sem_lance = primeira.sem_lance
    if primeira.paginas > LIMITE_PAGINAS:
        raise PaginaDesconhecida(f"a lista diz ter {primeira.paginas} páginas")
    for pagina in range(2, primeira.paginas + 1):
        dormir(PAUSA_S)
        lida = ler_lista(baixar(url_da_lista(pagina)))
        itens.update({i.numero: i for i in lida.itens})
        sem_lance += lida.sem_lance
    if len(itens) + sem_lance < primeira.total:
        raise PaginaDesconhecida(
            f"a lista veio cortada: {len(itens) + sem_lance} de {primeira.total} lotes"
        )
    return itens


def _interessa(item: ItemLista, configuracao: Configuracao, agora: datetime) -> bool:
    pref = configuracao.preferencias
    return (
        motivo_de_local(item.uf, item.cidade, pref.estados) is None
        and item.lance <= pref.preco_maximo
        and (item.tipo != TERRENO or Regra.TERRENO not in configuracao.regras.ligadas)
        and (item.leilao_em is None or item.leilao_em > agora)
    )


def _mudou(guardado: Imovel, item: ItemLista) -> bool:
    lote = guardado.lote
    return lote is None or (lote.lance_inicial, lote.leilao_em) != (item.lance, item.leilao_em)


def _assinatura(imoveis: list[Imovel]) -> str:
    linhas = sorted(f"{i.numero};{i.preco};{i.lote}" for i in imoveis)
    return hashlib.sha256("\n".join(linhas).encode()).hexdigest()


def coletar_mega(
    fabrica: sessionmaker[Session],
    baixar: Callable[[str], str],
    configuracao: Configuracao,
    relogio: Callable[[], datetime],
    dormir: Callable[[float], None],
    *,
    limite: int = LIMITE_LOTES,
    uma_vez_por_dia: bool = False,
) -> RelatorioMega:
    """Lê o Mega e grava, por estado, o que entrou, mudou e saiu. Falha não tira ninguém da lista.

    Levanta `LeituraAdiada`, sem acessar o site, se ele recusou o acesso hoje ou, com
    `uma_vez_por_dia`, se já foi lido hoje.
    """
    agora = relogio()
    _conferir_se_pode_ler(fabrica, agora, uma_vez_por_dia)
    with fabrica() as sessao:
        guardados = imoveis_ativos(sessao, fonte=FonteImovel.MEGA)
    ufs = sorted({*configuracao.preferencias.estados, *(i.uf for i in guardados.values())})

    try:
        itens = _ler_todas_as_paginas(baixar, dormir)
    except (ErroMega, PaginaDesconhecida) as erro:
        status = erro.status_http if isinstance(erro, ErroMega) else None
        return _registrar_falha(fabrica, ufs, agora, _Falha(str(erro), status))
    futuros = {n for n, i in guardados.items() if not lote_encerrado(i.lote, agora)}
    if parece_cortada(len(futuros & itens.keys()), len(futuros)):
        texto = f"a lista veio com {len(futuros & itens.keys())} dos {len(futuros)} lotes guardados"
        return _registrar_falha(fabrica, ufs, agora, _Falha(f"{texto}: parece cortada"))

    fila = [
        item
        for numero, item in itens.items()
        if (
            _mudou(guardados[numero], item)
            if numero in guardados
            else _interessa(item, configuracao, agora)
        )
    ]
    # Primeiro o que já está na lista do usuário; depois, o leilão mais próximo.
    fila.sort(
        key=lambda i: (
            i.numero not in guardados,
            i.leilao_em is None,
            i.leilao_em or agora,
            i.lance,
        )
    )
    atuais = {n: i for n, i in guardados.items() if n in itens}
    abertos = incompletos = desconhecidas = erros_seguidos = 0
    falha: _Falha | None = None
    for item in fila[:limite]:
        dormir(PAUSA_S)
        try:
            atuais[item.numero] = ler_lote(baixar(item.link), item)
        except BloqueioMega as erro:
            falha = _Falha(str(erro), erro.status_http)
            break
        except ErroMega as erro:
            incompletos += 1
            abertos += 1
            erros_seguidos += 1
            if erros_seguidos == ERROS_SEGUIDOS:
                falha = _Falha(f"parei depois de {ERROS_SEGUIDOS} erros seguidos: {erro}")
                break
            continue
        except PaginaDesconhecida:
            desconhecidas += 1
            incompletos += 1
        except LoteIncompleto:
            incompletos += 1
        abertos += 1
        erros_seguidos = 0
    if falha is None and abertos >= LOTES_PARA_DESCONFIAR and desconhecidas == abertos:
        falha = _Falha("nenhuma página de lote pôde ser lida: o site pode ter mudado de formato")
    registros = tuple(_gravar_estado(fabrica, uf, atuais, agora, falha) for uf in ufs)
    return RelatorioMega(registros, abertos, incompletos, len(fila) - abertos)


def _registrar_falha(
    fabrica: sessionmaker[Session], ufs: list[str], agora: datetime, falha: _Falha
) -> RelatorioMega:
    registros = tuple(
        RegistroColeta(
            agora,
            OrigemColeta.DOWNLOAD,
            ResultadoColeta.FALHA,
            status_http=falha.status_http,
            erro=falha.texto,
            uf=uf,
            fonte=FonteImovel.MEGA,
        )
        for uf in ufs
    )
    with fabrica.begin() as sessao:
        for registro in registros:
            registrar_coleta(sessao, registro)
    return RelatorioMega(registros)


def _gravar_estado(
    fabrica: sessionmaker[Session],
    uf: str,
    atuais: Mapping[str, Imovel],
    agora: datetime,
    falha: _Falha | None,
) -> RegistroColeta:
    """Grava o estado. Com `falha` no meio da leitura, o que foi lido fica, e o registro diz."""
    do_estado = [i for _, i in sorted(atuais.items()) if i.uf == uf]
    with fabrica.begin() as sessao:
        diferencas = comparar_listas(
            imoveis_ativos(sessao, uf, FonteImovel.MEGA),
            numeros_fora_da_lista(sessao, uf, FonteImovel.MEGA),
            do_estado,
        )
        mudou = bool(diferencas.entraram or diferencas.sairam or diferencas.alterados)
        assinatura = _assinatura(do_estado)
        if mudou:
            # A página não é guardada (traz dado pessoal): não há arquivo para apontar.
            versao = VersaoCsv(assinatura, None, "", agora, uf, FonteImovel.MEGA)
            gravar_nova_versao(sessao, versao, diferencas)
        if falha is not None:
            resultado = ResultadoColeta.FALHA
        else:
            resultado = ResultadoColeta.NOVA_VERSAO if mudou else ResultadoColeta.SEM_MUDANCA
        registro = RegistroColeta(
            agora,
            OrigemColeta.DOWNLOAD,
            resultado,
            status_http=falha.status_http if falha is not None else 200,
            hash_csv=assinatura,
            entraram=diferencas.entraram,
            sairam=len(diferencas.sairam),
            alterados=len(diferencas.alterados),
            erro=falha.texto if falha is not None else None,
            uf=uf,
            fonte=FonteImovel.MEGA,
        )
        registrar_coleta(sessao, registro)
    return registro
