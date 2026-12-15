"""O início do Radar: os melhores pela sobra, as novidades e a contagem do ícone."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import (
    fotos_das_ultimas_visitas,
    gravar_marcas_abertura,
    ler_marcas_abertura,
    numeros_com_evento_desde,
    quedas_de_preco,
)
from radar.core.configuracao import Configuracao
from radar.core.historico import EventoHistorico
from radar.core.inicio import (
    JANELA_PRIMEIRA_ABERTURA,
    Novidade,
    melhores,
    novidades,
    oportunidades_novas,
    registrar_abertura,
)
from radar.servicos.avaliacao import ImovelAvaliado, avaliar_com_estado


@dataclass(frozen=True)
class Inicio:
    desde: datetime
    melhores: list[ImovelAvaliado]
    # As novidades que não estão em `melhores`: quem pode ser melhor primeiro, depois por número.
    novidades: list[ImovelAvaliado]
    marcas: dict[str, Novidade]
    fotos: dict[str, tuple[str, ...]]


def _novidades_desde(
    sessao: Session, avaliados: Sequence[ImovelAvaliado], desde: datetime
) -> dict[str, Novidade]:
    return novidades(
        avaliados,
        numeros_com_evento_desde(sessao, desde, EventoHistorico.ENTROU),
        numeros_com_evento_desde(sessao, desde, EventoHistorico.VOLTOU),
        quedas_de_preco(sessao, desde),
    )


def abrir_radar(sessao: Session, configuracao: Configuracao, agora: datetime) -> Inicio:
    """Registra a abertura e monta o início contra o começo da janela das novidades."""
    marcas = registrar_abertura(ler_marcas_abertura(sessao), agora)
    gravar_marcas_abertura(sessao, marcas)
    avaliados = avaliar_com_estado(sessao, configuracao, agora)
    novas = _novidades_desde(sessao, avaliados, marcas.desde)
    top = melhores(avaliados)
    em_top = {a.resultado.imovel.numero for a in top}
    candidatas = [a for a in avaliados if a.resultado.imovel.numero in novas]
    ordem = {
        a.resultado.imovel.numero: i for i, a in enumerate(oportunidades_novas(avaliados, novas))
    }
    restantes = sorted(
        (a for a in candidatas if a.resultado.imovel.numero not in em_top),
        key=lambda a: (
            a.resultado.imovel.numero not in ordem,
            ordem.get(a.resultado.imovel.numero, 0),
            a.resultado.imovel.numero,
        ),
    )
    return Inicio(
        desde=marcas.desde,
        melhores=top,
        novidades=restantes,
        marcas=novas,
        fotos=fotos_das_ultimas_visitas(sessao),
    )


def novidades_atuais(
    sessao: Session, avaliados: Sequence[ImovelAvaliado], agora: datetime
) -> dict[str, Novidade]:
    """As novidades contra o `desde` gravado, sem registrar abertura (sem marcas: 24 h)."""
    marcas = ler_marcas_abertura(sessao)
    desde = marcas.desde if marcas is not None else agora - JANELA_PRIMEIRA_ABERTURA
    return _novidades_desde(sessao, avaliados, desde)


def contar_oportunidades(
    sessao: Session, configuracao: Configuracao, agora: datetime
) -> list[ImovelAvaliado]:
    """As oportunidades novas desde a última abertura (sem marcas: 24 h), a melhor primeiro."""
    marcas = ler_marcas_abertura(sessao)
    desde = marcas.ultima if marcas is not None else agora - JANELA_PRIMEIRA_ABERTURA
    avaliados = avaliar_com_estado(sessao, configuracao, agora)
    return oportunidades_novas(avaliados, _novidades_desde(sessao, avaliados, desde))
