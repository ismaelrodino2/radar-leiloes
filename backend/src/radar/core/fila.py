from datetime import datetime, timedelta

VERIFICACAO_ANTIGA = timedelta(days=30)
PREFIXO_LINK = "https://venda-imoveis.caixa.gov.br/"


def pode_entrar_na_fila(*, passou: bool, ativo: bool, link: str) -> bool:
    """A extensão só visita imóvel ativo, que passa na etapa 1 e tem página na Caixa."""
    return passou and ativo and link.startswith(PREFIXO_LINK)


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
