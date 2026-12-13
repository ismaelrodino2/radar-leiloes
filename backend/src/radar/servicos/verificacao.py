from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    atualizar_leitura,
    gravar_visita,
    imovel_existe,
    ler_configuracao,
    visitas_para_reprocessar,
)
from radar.core.achados import Achado
from radar.core.estado import EstadoImovel, StatusVisita
from radar.core.pagina import Link, interpretar_pagina
from radar.servicos.avaliacao import avaliar_com_estado


class ImovelDesconhecido(Exception):
    """A visita cita um número que o radar nunca coletou."""


@dataclass(frozen=True)
class VisitaRecebida:
    numero: str
    url_final: str
    status: StatusVisita
    texto: str
    links: tuple[Link, ...]
    imagens: tuple[str, ...]
    erro: str | None


@dataclass(frozen=True)
class RespostaVisita:
    id: int
    estado: EstadoImovel
    achados: tuple[Achado, ...]


def registrar_visita(
    fabrica: sessionmaker[Session], visita: VisitaRecebida, agora: datetime
) -> RespostaVisita:
    """Guarda a visita e, se a página foi lida (`ok`), a interpretação dela.

    Número desconhecido não grava nada. Sem configuração, o estado fica `nao_verificado`: o
    radar ainda não sabe se o imóvel passa na etapa 1.
    """
    leitura = (
        interpretar_pagina(visita.texto, visita.links, visita.imagens)
        if visita.status is StatusVisita.OK
        else None
    )
    with fabrica.begin() as sessao:
        if not imovel_existe(sessao, visita.numero):
            raise ImovelDesconhecido(visita.numero)
        id_visita = gravar_visita(sessao, visita, agora, leitura)
        configuracao = ler_configuracao(sessao)
        estado = EstadoImovel.NAO_VERIFICADO
        if configuracao is not None:
            avaliados = avaliar_com_estado(sessao, configuracao, agora, {visita.numero})
            if avaliados:
                estado = avaliados[0].estado
    return RespostaVisita(id_visita, estado, leitura.achados if leitura is not None else ())


def reprocessar_visitas(fabrica: sessionmaker[Session], agora: datetime) -> int:
    """Reaplica o parser atual às visitas `ok` e devolve quantas mudaram de resultado."""
    mudaram = 0
    with fabrica.begin() as sessao:
        for guardada in visitas_para_reprocessar(sessao):
            leitura = interpretar_pagina(guardada.texto, guardada.links, guardada.imagens)
            if atualizar_leitura(sessao, guardada.id, leitura, agora):
                mudaram += 1
    return mudaram
