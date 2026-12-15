"""As regras do ciclo diário de coleta: quem baixar agora e quando mandar o e-mail.

Código puro: o banco e o relógio ficam em `servicos/ciclo.py`.
"""

from collections.abc import Collection, Mapping, Sequence
from datetime import date, datetime

from radar.core.edital import FUSO

# Depois dessa hora (de São Paulo) o e-mail sai mesmo com estado faltando.
HORA_LIMITE_DO_CICLO = 10


def dia_local(quando: datetime) -> date:
    """O dia civil em São Paulo: o ciclo vira à meia-noite de lá, não à de UTC."""
    return quando.astimezone(FUSO).date()


def pendentes(
    ufs: Collection[str],
    ultima_ok: Mapping[str, datetime | None],
    ultima_tentativa: Mapping[str, datetime | None],
    agora: datetime,
) -> list[str]:
    """Os estados sem coleta que deu certo hoje, o tentado há mais tempo primeiro.

    Quem nunca foi tentado vem antes de todos. A ordem é pela última tentativa (com sucesso
    ou não): um estado que falha sempre não toma as rodadas dos outros.
    """
    hoje = dia_local(agora)
    faltam = [uf for uf in ufs if (ok := ultima_ok.get(uf)) is None or dia_local(ok) != hoje]

    def chave(uf: str) -> tuple[bool, datetime, str]:
        tentativa = ultima_tentativa.get(uf)
        return (tentativa is not None, tentativa or agora, uf)

    return sorted(faltam, key=chave)


def deve_enviar_email(
    pendentes: Sequence[str], ultimo_diario: datetime | None, agora: datetime
) -> bool:
    """Uma vez por dia: quando não falta estado, ou depois da hora limite com estado faltando."""
    if ultimo_diario is not None and dia_local(ultimo_diario) == dia_local(agora):
        return False
    if not pendentes:
        return True
    return agora.astimezone(FUSO).hour >= HORA_LIMITE_DO_CICLO
