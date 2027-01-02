"""O início do Radar: os melhores pela sobra, as novidades e a contagem do ícone."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import (
    fotos_das_ultimas_visitas,
    gravar_marcas_abertura,
    ler_marcas_abertura,
    maior_id_do_historico,
    numeros_por_evento,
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

# Quem avalia a lista: a API passa a versão guardada na memória.
Avaliador = Callable[[Session, Configuracao, datetime], list[ImovelAvaliado]]


@dataclass(frozen=True)
class Inicio:
    desde: datetime
    melhores: list[ImovelAvaliado]
    # As novidades que não estão em `melhores`: quem pode ser melhor primeiro, depois por número.
    novidades: list[ImovelAvaliado]
    marcas: dict[str, Novidade]
    fotos: dict[str, tuple[str, ...]]


def _novidades_na_janela(
    sessao: Session,
    avaliados: Sequence[ImovelAvaliado],
    desde: datetime,
    apos_id: int | None,
    ate_id: int,
) -> tuple[dict[str, Novidade], set[str]]:
    """As novidades entre dois ids do histórico, e quem entrou ou voltou; sem `apos_id`, desde o
    horário `desde`.

    O id vale mais que o horário: a coleta carimba o horário do início e grava no fim, então um
    evento gravado depois de uma abertura pode ter horário anterior a ela.
    """
    inicio = None if apos_id is not None else desde
    janela = {"apos_id": apos_id, "ate_id": ate_id}
    entraram, voltaram = numeros_por_evento(
        sessao, inicio, EventoHistorico.ENTROU, EventoHistorico.VOLTOU, **janela
    )
    quedas = quedas_de_preco(sessao, inicio, **janela)
    return novidades(avaliados, entraram, voltaram, quedas), entraram | voltaram


def abrir_radar(
    sessao: Session,
    configuracao: Configuracao,
    agora: datetime,
    avaliar: Avaliador = avaliar_com_estado,
) -> Inicio:
    """Registra a abertura e monta o início contra o começo da janela das novidades."""
    # Lido antes de tudo: o que a coleta gravar depois fica para a próxima abertura.
    historico_ate = maior_id_do_historico(sessao)
    marcas = registrar_abertura(ler_marcas_abertura(sessao), agora, historico_ate)
    gravar_marcas_abertura(sessao, marcas)
    avaliados = avaliar(sessao, configuracao, agora)
    novas, _ = _novidades_na_janela(sessao, avaliados, marcas.desde, marcas.desde_id, historico_ate)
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


def _janela_das_novidades(sessao: Session, agora: datetime) -> tuple[datetime, int | None, int]:
    """O começo da janela das novidades (horário e id) e o fim (maior id); sem marcas: 24 h."""
    historico_ate = maior_id_do_historico(sessao)
    marcas = ler_marcas_abertura(sessao)
    if marcas is None:
        return agora - JANELA_PRIMEIRA_ABERTURA, None, historico_ate
    return marcas.desde, marcas.desde_id, historico_ate


def novidades_e_novos_na_lista(
    sessao: Session, avaliados: Sequence[ImovelAvaliado], agora: datetime
) -> tuple[dict[str, Novidade], set[str]]:
    """As novidades e quem entrou ou voltou, os dois na mesma janela, lida uma vez só.

    Duas leituras separadas das marcas poderiam pegar aberturas diferentes se `POST /inicio`
    gravasse entre elas: o mesmo imóvel seria "novo" numa conta e não na outra.
    """
    desde, apos_id, historico_ate = _janela_das_novidades(sessao, agora)
    return _novidades_na_janela(sessao, avaliados, desde, apos_id, historico_ate)


def novidades_atuais(
    sessao: Session, avaliados: Sequence[ImovelAvaliado], agora: datetime
) -> dict[str, Novidade]:
    """As novidades contra a marca anterior gravada, sem registrar abertura (sem marcas: 24 h)."""
    return novidades_e_novos_na_lista(sessao, avaliados, agora)[0]


def numeros_novos_na_lista(sessao: Session, agora: datetime) -> set[str]:
    """Quem entrou ou voltou na mesma janela de `novidades_atuais`, sem registrar abertura."""
    return novidades_e_novos_na_lista(sessao, [], agora)[1]


def contar_oportunidades(
    sessao: Session,
    configuracao: Configuracao,
    agora: datetime,
    avaliar: Avaliador = avaliar_com_estado,
) -> list[ImovelAvaliado]:
    """As oportunidades novas desde a última abertura (sem marcas: 24 h), a melhor primeiro."""
    historico_ate = maior_id_do_historico(sessao)
    marcas = ler_marcas_abertura(sessao)
    avaliados = avaliar(sessao, configuracao, agora)
    if marcas is None:
        desde, apos_id = agora - JANELA_PRIMEIRA_ABERTURA, None
    else:
        desde, apos_id = marcas.ultima, marcas.ultima_id
    novas, _ = _novidades_na_janela(sessao, avaliados, desde, apos_id, historico_ate)
    return oportunidades_novas(avaliados, novas)
