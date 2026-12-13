from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import gravar_visita, imovel_existe
from radar.core.estado import StatusVisita
from radar.core.pagina import Link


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


def registrar_visita(
    fabrica: sessionmaker[Session], visita: VisitaRecebida, agora: datetime
) -> int:
    """Guarda o texto bruto da visita. Número desconhecido não grava nada."""
    with fabrica.begin() as sessao:
        if not imovel_existe(sessao, visita.numero):
            raise ImovelDesconhecido(visita.numero)
        return gravar_visita(sessao, visita, agora)
