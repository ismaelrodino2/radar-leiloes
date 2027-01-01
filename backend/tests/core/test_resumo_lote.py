"""O e-mail com lotes de leiloeiro (Mega): item, leilão encerrado, lembrete e saúde."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from radar.core.avaliado import ImovelAvaliado
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from radar.core.estado import EstadoImovel
from radar.core.funil import aplicar_etapa1
from radar.core.historico import EventoHistorico, RegistroHistorico
from radar.core.imovel import FonteImovel
from radar.core.regras import Regra
from radar.core.resumo import (
    ResumoDiario,
    SaudeRadar,
    juntar_saude_do_mega,
    montar_resumo,
    renderizar_resumo,
)
from tests.fabricas import avaliado, custos, lote_mega, preferencias, regras

LEILAO = datetime(2027, 1, 12, 14, 50, tzinfo=UTC)  # 11:50 em Brasília
BOA = SaudeRadar("Última coleta: RS 01/01/2027 07:00, sem mudança.", alerta=False)


def _lote(
    acompanhado: bool = False, estado: EstadoImovel = EstadoImovel.CABE_NO_CAIXA, **campos: Any
) -> ImovelAvaliado:
    [r] = aplicar_etapa1([lote_mega(**campos)], preferencias(), custos(), regras())
    return ImovelAvaliado(r, estado, None, False, acompanhado=acompanhado)


def _resumo(avaliados: list[ImovelAvaliado], agora: datetime, **extra: Any) -> ResumoDiario:
    padrao: dict[str, Any] = {"entraram_desde": set(), "sairam": []}
    return montar_resumo(
        avaliados,
        quedas=[],
        red_flags_novas=set(),
        saude=BOA,
        desde=agora - timedelta(days=1),
        ligadas=frozenset(Regra),
        agora=agora,
        **{**padrao, **extra},
    )


def test_item_do_mega_diz_a_fonte_a_data_e_o_lance() -> None:
    agora = LEILAO - timedelta(days=8)
    resumo = _resumo([_lote(), avaliado(numero="2")], agora, entraram_desde={"MEGA-1", "2"})
    mensagem = renderizar_resumo(resumo, None)
    assert "valor alvo R$ 147.250,00" in mensagem.texto
    assert "Mega Leilões · leilão em 12/01/2027 11:50 · lance inicial R$ 117.800,00" in (
        mensagem.texto
    )
    assert "Abrir no Mega Leilões" in mensagem.html and "Abrir na Caixa" in mensagem.html
    assert mensagem.texto.count("Mega Leilões") == 1


def test_lembrete_do_acompanhado_ate_tres_dias_antes() -> None:
    seguido = [_lote(acompanhado=True)]
    assert _resumo(seguido, LEILAO - timedelta(days=3, minutes=1)).lembretes == ()
    resumo = _resumo(seguido, LEILAO - timedelta(days=3))
    assert [i.numero for i in resumo.lembretes] == ["MEGA-1"] and not resumo.vazio
    assert resumo.lembrados == {("MEGA-1", LEILAO.isoformat())}
    mensagem = renderizar_resumo(resumo, None)
    assert mensagem.assunto == "Radar: 1 leilão chegando"
    assert "== Leilão em até 3 dias ==" in mensagem.texto
    assert _resumo(seguido, LEILAO + timedelta(minutes=1)).lembretes == ()


def test_lembrete_sai_uma_vez_por_data_de_leilao() -> None:
    agora = LEILAO - timedelta(days=2)
    ja = {("MEGA-1", LEILAO.isoformat())}
    assert _resumo([_lote(acompanhado=True)], agora, ja_lembrados=ja).vazio
    outra_data = {("MEGA-1", (LEILAO - timedelta(days=30)).isoformat())}
    assert _resumo([_lote(acompanhado=True)], agora, ja_lembrados=outra_data).lembretes


def test_sem_lembrete_de_quem_nao_e_seguido_ou_ja_saiu() -> None:
    agora = LEILAO - timedelta(days=1)
    saiu = _lote(acompanhado=True, estado=EstadoImovel.SAIU_DA_LISTA)
    assert _resumo([_lote(), saiu], agora).vazio


def test_leilao_que_acabou_nao_e_saiu_da_lista() -> None:
    agora = LEILAO + timedelta(days=1)
    registro = RegistroHistorico(agora, EventoHistorico.SAIU, lote_mega())
    saiu = _lote(estado=EstadoImovel.SAIU_DA_LISTA)
    assert _resumo([saiu], agora, sairam=[registro]).vazio
    resumo = _resumo([replace(saiu, acompanhado=True)], agora, sairam=[registro])
    assert resumo.acompanhados[0].motivo == "o leilão já aconteceu e o lote saiu do site"
    retirado = _resumo([saiu], LEILAO - timedelta(days=1), sairam=[registro])
    assert [i.numero for i in retirado.sairam] == ["MEGA-1"]


def _leitura(quando: datetime, falhou: bool = False, uf: str = "RS") -> RegistroColeta:
    return RegistroColeta(
        quando,
        OrigemColeta.DOWNLOAD,
        ResultadoColeta.FALHA if falhou else ResultadoColeta.SEM_MUDANCA,
        status_http=403 if falhou else 200,
        uf=uf,
        fonte=FonteImovel.MEGA,
    )


def test_saude_do_mega() -> None:
    agora = datetime(2027, 1, 2, 13, 0, tzinfo=UTC)
    assert juntar_saude_do_mega(BOA, [], agora) == BOA  # nunca ligado: nada a dizer
    boa = juntar_saude_do_mega(BOA, [_leitura(agora), _leitura(agora, uf="SC")], agora)
    assert boa.texto == f"{BOA.texto} Mega lido em 02/01/2027 10:00." and not boa.alerta
    falha = juntar_saude_do_mega(BOA, [_leitura(agora, falhou=True)], agora)
    assert falha.alerta and falha.texto == (
        "Atenção: a última leitura do Mega falhou (status 403)."
    )
    assert juntar_saude_do_mega(BOA, [_leitura(agora - timedelta(hours=27))], agora).alerta
    # Quem desligou o Mega não recebe aviso para sempre.
    assert juntar_saude_do_mega(BOA, [_leitura(agora - timedelta(days=8))], agora) == BOA


def test_alerta_da_caixa_e_do_mega_ficam_juntos() -> None:
    agora = datetime(2027, 1, 2, 13, 0, tzinfo=UTC)
    caixa = SaudeRadar("Atenção: RS: a última coleta falhou.", alerta=True)
    junto = juntar_saude_do_mega(caixa, [_leitura(agora, falhou=True)], agora)
    assert junto.texto == (
        "Atenção: RS: a última coleta falhou. A última leitura do Mega falhou (status 403)."
    )
    assert juntar_saude_do_mega(caixa, [_leitura(agora)], agora) == caixa
