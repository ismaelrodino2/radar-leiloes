from datetime import UTC, datetime, timedelta

from radar.core.fila import PREFIXO_LINK, pode_entrar_na_fila, precisa_verificar, verificacao_antiga

T1 = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
HORA = timedelta(hours=1)


def test_regras_da_fila() -> None:
    t = T1
    assert precisa_verificar(None, t, None)
    assert not precisa_verificar(t + HORA, t, None)
    assert precisa_verificar(t, t + HORA, None)  # mudou no CSV depois da visita
    assert precisa_verificar(t, t - HORA, t + HORA)  # pediu "verificar de novo"
    assert not precisa_verificar(t, t - HORA, t - HORA)  # pedido antigo, já atendido
    assert verificacao_antiga(t, t + timedelta(days=31))
    assert not verificacao_antiga(t, t + timedelta(days=29))


def test_so_entra_na_fila_quem_esta_ativo_passa_na_etapa_1_e_tem_link_da_caixa() -> None:
    link = f"{PREFIXO_LINK}sistema/detalhe-imovel.asp?hdnimovel=1"
    assert pode_entrar_na_fila(passou=True, ativo=True, link=link)
    assert not pode_entrar_na_fila(passou=False, ativo=True, link=link)
    assert not pode_entrar_na_fila(passou=True, ativo=False, link=link)
    assert not pode_entrar_na_fila(passou=True, ativo=True, link="https://exemplo.test/1")
