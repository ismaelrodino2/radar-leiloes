from datetime import datetime, timedelta

VERIFICACAO_ANTIGA = timedelta(days=30)


def precisa_verificar(
    ultima_visita_em: datetime | None,
    ultima_mudanca_em: datetime,
    reverificar_em: datetime | None,
) -> bool:
    """Sem visita, ou mudança no CSV depois da visita, ou pedido depois da visita."""
    if ultima_visita_em is None:
        return True
    if ultima_mudanca_em > ultima_visita_em:
        return True
    return reverificar_em is not None and reverificar_em > ultima_visita_em


def verificacao_antiga(visitada_em: datetime, agora: datetime) -> bool:
    return agora - visitada_em > VERIFICACAO_ANTIGA
