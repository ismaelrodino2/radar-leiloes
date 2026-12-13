from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import (
    pedidos_de_reverificacao,
    ultimas_mudancas,
    ultimas_visitas,
)
from radar.core.configuracao import Configuracao
from radar.core.fila import pode_entrar_na_fila, precisa_verificar
from radar.servicos.avaliacao import avaliar_ativos

_NUNCA = datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True)
class ItemFila:
    numero: str
    link: str


def montar_fila(sessao: Session, configuracao: Configuracao, limite: int = 10) -> list[ItemFila]:
    """Quem passou na etapa 1 e precisa de visita, do menor ao maior caixa necessário."""
    avaliacao = avaliar_ativos(sessao, configuracao)
    if avaliacao is None:
        return []
    visitas = ultimas_visitas(sessao, so_ok=True)  # erro e desafio tentam de novo
    mudancas = ultimas_mudancas(sessao)
    pedidos = pedidos_de_reverificacao(sessao)
    candidatos = [
        r
        for r in avaliacao.resultados
        # `avaliar_ativos` só traz quem está na lista.
        if pode_entrar_na_fila(passou=r.passou, ativo=True, link=r.imovel.link)
        and precisa_verificar(
            visitas.get(r.imovel.numero),
            mudancas.get(r.imovel.numero, _NUNCA),
            pedidos.get(r.imovel.numero),
        )
    ]
    candidatos.sort(key=lambda r: (r.caixa.total, r.imovel.numero))
    return [ItemFila(r.imovel.numero, r.imovel.link) for r in candidatos[:limite]]
