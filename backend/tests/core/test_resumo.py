from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from radar.core import localizacao
from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.avaliado import ImovelAvaliado
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from radar.core.edital import FUSO
from radar.core.estado import EstadoImovel
from radar.core.historico import EventoHistorico, QuedaPreco, RegistroHistorico
from radar.core.imovel import Modalidade
from radar.core.localizacao import (
    ATRIBUICAO_MAPAS,
    AvaliacaoLocalizacao,
    PrecisaoEndereco,
    avaliar_localizacao,
)
from radar.core.regras import Regra
from radar.core.resumo import (
    linha_localizacao,
    montar_resumo,
    renderizar_resumo,
    renderizar_verificacao,
    saude_do_radar,
    ultima_rodada,
)
from radar.core.textos import ROTULO_REGRA
from tests.fabricas import HORA, MEDICAO_FRACA, avaliado

T1 = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
DESDE = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)  # 07:00 em Brasília
LIGADAS = frozenset(Regra)
GRAVAME = Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA)
SEM_COLETA = saude_do_radar({}, T1)
FALHA_302 = RegistroColeta(T1, OrigemColeta.DOWNLOAD, ResultadoColeta.FALHA, status_http=302)


def test_nada_mudou_vira_uma_linha_com_saude() -> None:
    saude = saude_do_radar({"RS": (FALHA_302, None)}, T1)
    m = renderizar_resumo(
        montar_resumo([], set(), [], [], set(), saude, DESDE, ligadas=LIGADAS), None
    )
    assert m.assunto == "Radar: nada mudou"
    assert "Nada mudou desde 11/12/2026 07:00." in m.texto
    assert "Atenção: RS: a última coleta falhou (status 302)" in m.texto
    assert "Estudo e triagem, não assessoria jurídica nem financeira." in m.texto
    assert "Desconto sobre a avaliação do banco; confira o valor de mercado." in m.texto


def test_saude_da_coleta_sem_mudanca() -> None:
    coleta = RegistroColeta(
        datetime(2026, 12, 12, 9, 0, tzinfo=UTC),  # 06:00 em Brasília
        OrigemColeta.DOWNLOAD,
        ResultadoColeta.SEM_MUDANCA,
    )
    saude = saude_do_radar({"RS": (coleta, coleta)}, T1)
    r = montar_resumo([], set(), [], [], set(), saude, DESDE, ligadas=LIGADAS)
    assert "Última coleta: RS 12/12/2026 06:00, sem mudança." in renderizar_resumo(r, None).texto


def test_novos_e_quedas_com_contagem_no_assunto() -> None:
    novo = avaliado(numero="1")
    caiu = avaliado(numero="2", preco=Decimal("140000.00"))
    queda = QuedaPreco(caiu.resultado.imovel, Decimal("150000.00"), T1)
    r = montar_resumo([novo, caiu], {"1"}, [queda], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert [i.numero for i in r.novos] == ["1"]
    assert [i.numero for i in r.quedas] == ["2"]
    assert renderizar_resumo(r, None).assunto == "Radar: 1 novo, 1 queda de preço"


def test_item_traz_cidade_bairro_preco_caixa_motivo_e_link() -> None:
    sfi = avaliado(
        numero="1", modalidade=Modalidade.LEILAO_SFI, bairro="CENTRO", preco=Decimal("120000.00")
    )
    r = montar_resumo([sfi], {"1"}, [], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    [item] = r.novos
    assert item.rotulo_preco == "lance mínimo" and item.preco == Decimal("120000.00")
    assert item.cidade == "PORTO ALEGRE" and item.bairro == "CENTRO"
    assert item.caixa_necessario == sfi.resultado.caixa.total
    assert item.motivo.startswith("cabe no seu caixa com sobra de R$ ")
    assert item.link == sfi.resultado.imovel.link
    texto = renderizar_resumo(r, None).texto
    assert "lance mínimo R$ 120.000,00" in texto and item.link in texto


def test_acompanhado_vai_para_o_destaque() -> None:
    caiu = avaliado(numero="2", acompanhado=True, preco=Decimal("140000.00"))
    queda = QuedaPreco(caiu.resultado.imovel, Decimal("150000.00"), T1)
    r = montar_resumo([caiu], set(), [queda], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert r.quedas == ()
    assert r.acompanhados[0].motivo == "caiu de R$ 150.000,00 para R$ 140.000,00"


def test_acompanhado_que_saiu_da_lista() -> None:
    saiu = avaliado(numero="4", acompanhado=True, passou=False, estado=EstadoImovel.SAIU_DA_LISTA)
    registro = RegistroHistorico(T1, EventoHistorico.SAIU, saiu.resultado.imovel)
    r = montar_resumo([saiu], set(), [], [registro], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert r.sairam == () and r.acompanhados[0].motivo == "saiu da lista"


def test_saiu_so_conta_de_quem_passava() -> None:
    passava = avaliado(numero="5", estado=EstadoImovel.SAIU_DA_LISTA)
    fora = avaliado(numero="6", passou=False, estado=EstadoImovel.SAIU_DA_LISTA)
    registros = [
        RegistroHistorico(T1, EventoHistorico.SAIU, a.resultado.imovel) for a in (passava, fora)
    ]
    r = montar_resumo(
        [passava, fora], set(), [], registros, set(), SEM_COLETA, DESDE, ligadas=LIGADAS
    )
    assert [i.numero for i in r.sairam] == ["5"]
    assert renderizar_resumo(r, None).assunto == "Radar: 1 saiu da lista"


def test_red_flag_nova_com_a_regra_no_motivo() -> None:
    flag = avaliado(numero="7", achados=(GRAVAME,), estado=EstadoImovel.RED_FLAG)
    r = montar_resumo(
        [flag], set(), [], [], {("7", Regra.GRAVAME)}, SEM_COLETA, DESDE, ligadas=LIGADAS
    )
    assert [i.motivo for i in r.red_flags] == ["red flag nova: gravame"]
    seguido = avaliado(numero="8", acompanhado=True, achados=(GRAVAME,))
    r = montar_resumo(
        [seguido], set(), [], [], {("8", Regra.GRAVAME)}, SEM_COLETA, DESDE, ligadas=LIGADAS
    )
    assert r.red_flags == () and r.acompanhados[0].motivo == "red flag nova: gravame"


def test_red_flag_que_so_a_ia_achou_diz_a_fonte() -> None:
    penhora = Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.MATRICULA_IA, "R-4: penhora")
    so_ia = replace(avaliado(numero="7", estado=EstadoImovel.RED_FLAG), achados_ia=(penhora,))
    r = montar_resumo(
        [so_ia], set(), [], [], {("7", Regra.GRAVAME)}, SEM_COLETA, DESDE, ligadas=LIGADAS
    )
    assert [i.motivo for i in r.red_flags] == [
        "red flag nova: gravame (matrícula, lida por IA — confira no PDF)"
    ]
    ocupado = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.EDITAL_IA, "confira no edital")
    edital = replace(avaliado(numero="9", estado=EstadoImovel.RED_FLAG), achados_ia=(ocupado,))
    r = montar_resumo(
        [edital], set(), [], [], {("9", Regra.OCUPADO)}, SEM_COLETA, DESDE, ligadas=LIGADAS
    )
    assert [i.motivo for i in r.red_flags] == [
        "red flag nova: ocupado (edital, lido por IA — confira no edital)"
    ]
    # Com a página dizendo o mesmo, a red flag não é só da IA.
    as_duas = replace(
        avaliado(numero="8", achados=(GRAVAME,), estado=EstadoImovel.RED_FLAG),
        achados_ia=(penhora,),
    )
    r = montar_resumo(
        [as_duas], set(), [], [], {("8", Regra.GRAVAME)}, SEM_COLETA, DESDE, ligadas=LIGADAS
    )
    assert [i.motivo for i in r.red_flags] == ["red flag nova: gravame"]


def test_quem_nao_passa_nao_entra() -> None:
    fora = avaliado(numero="3", passou=False)
    assert montar_resumo([fora], {"3"}, [], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS).vazio


def test_ordem_das_secoes_no_texto() -> None:
    seguido = avaliado(numero="1", acompanhado=True)
    novo = avaliado(numero="2")
    caiu = avaliado(numero="3", preco=Decimal("140000.00"))
    queda = QuedaPreco(caiu.resultado.imovel, Decimal("150000.00"), T1)
    flag = avaliado(numero="4", achados=(GRAVAME,), estado=EstadoImovel.RED_FLAG)
    saiu = avaliado(numero="5", estado=EstadoImovel.SAIU_DA_LISTA)
    registro = RegistroHistorico(T1, EventoHistorico.SAIU, saiu.resultado.imovel)
    r = montar_resumo(
        [seguido, novo, caiu, flag, saiu],
        {"1", "2"},
        [queda],
        [registro],
        {("4", Regra.GRAVAME)},
        SEM_COLETA,
        DESDE,
        ligadas=LIGADAS,
    )
    texto = renderizar_resumo(r, None).texto
    titulos = [
        "Acompanhados",
        "Novos que cabem no caixa",
        "Quedas de preço",
        "Red flags novas",
        "Saíram da lista",
    ]
    posicoes = [texto.index(t) for t in titulos]
    assert posicoes == sorted(posicoes)


def test_html_escapa_texto_do_csv() -> None:
    novo = avaliado(numero="1", bairro="VILA <A> & CIA")
    r = montar_resumo([novo], {"1"}, [], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    m = renderizar_resumo(r, "http://radar.localhost/")
    assert "VILA &lt;A&gt; &amp; CIA" in m.html and "VILA <A> & CIA" in m.texto
    assert 'href="http://radar.localhost/"' in m.html


def test_sem_link_do_radar_explica_o_icone() -> None:
    r = montar_resumo([], set(), [], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert "clique no ícone do Radar no Chrome" in renderizar_resumo(r, None).texto


def test_verificacao_sob_demanda() -> None:
    avaliados = [avaliado(numero=str(n)) for n in range(1, 6)]
    m = renderizar_verificacao(avaliados, None, ligadas=LIGADAS, saude=SEM_COLETA)
    assert m.assunto == "Radar: resultado da verificação (5 imóveis)"
    assert "Estudo e triagem, não assessoria jurídica nem financeira." in m.texto
    assert renderizar_verificacao(
        avaliados[:1], None, ligadas=LIGADAS, saude=SEM_COLETA
    ).assunto == ("Radar: resultado da verificação (1 imóvel)")


def test_ultima_rodada() -> None:
    hs = [T1, T1 + timedelta(minutes=5), T1 + HORA, T1 + HORA + timedelta(minutes=8)]
    assert ultima_rodada(hs) == (T1 + HORA, T1 + HORA + timedelta(minutes=8))
    assert ultima_rodada([]) is None


def test_todo_regra_tem_rotulo() -> None:
    assert set(ROTULO_REGRA) == set(Regra)


def test_coleta_que_falhou_aparece_no_topo_em_destaque() -> None:
    saude = saude_do_radar({"RS": (FALHA_302, None)}, T1)
    novo = avaliado(numero="1")
    for entraram, avaliados in (({"1"}, [novo]), (set(), [])):
        r = montar_resumo(avaliados, entraram, [], [], set(), saude, DESDE, ligadas=LIGADAS)
        m = renderizar_resumo(r, None)
        falha = "Atenção: RS: a última coleta falhou (status 302); nenhuma coleta deu certo ainda."
        assert m.texto.startswith(falha)
        assert m.texto.count(falha) == 1
        topo = m.html.index(f'<strong style="color:#b91c1c">{falha}</strong>')
        assert topo < m.html.index("<ul>" if entraram else "Nada mudou")


def test_queda_mostra_a_queda_e_depois_o_motivo() -> None:
    caiu = avaliado(numero="2", preco=Decimal("140000.00"))
    queda = QuedaPreco(caiu.resultado.imovel, Decimal("150000.00"), T1)
    r = montar_resumo([caiu], set(), [queda], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert r.quedas[0].motivo.startswith("caiu de R$ 150.000,00 para R$ 140.000,00; cabe no seu")


def test_verificacao_motivo_de_cada_item() -> None:
    flag = avaliado(numero="1", achados=(GRAVAME,), estado=EstadoImovel.RED_FLAG)
    bom = avaliado(numero="2")
    ocupado = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.PAGINA)
    fora = avaliado(numero="3", passou=False)
    fora_com_alerta = avaliado(numero="4", passou=False, achados=(ocupado,))
    ligadas = LIGADAS - {Regra.OCUPADO}
    m = renderizar_verificacao(
        [flag, bom, fora, fora_com_alerta], None, ligadas=ligadas, saude=SEM_COLETA
    )
    linhas = m.texto.splitlines()
    assert "red flag: gravame" in linhas
    assert any(linha.startswith("cabe no seu caixa com sobra de") for linha in linhas)
    assert "fora do funil" in linhas
    assert "alerta: ocupado" in linhas
    assert "red flag nova" not in m.texto


def test_html_escapa_aspas_cidade_e_link() -> None:
    base = avaliado(numero="1")
    imovel_estranho = replace(
        base.resultado.imovel,
        cidade='PORTO "X" <ALEGRE>',
        bairro='VILA "A"',
        link='https://exemplo.test/a?x=1&y="2"',
    )
    novo = replace(base, resultado=replace(base.resultado, imovel=imovel_estranho))
    r = montar_resumo([novo], {"1"}, [], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    m = renderizar_resumo(r, None)
    assert "PORTO &quot;X&quot; &lt;ALEGRE&gt;" in m.html and "VILA &quot;A&quot;" in m.html
    assert 'href="https://exemplo.test/a?x=1&amp;y=&quot;2&quot;"' in m.html
    assert 'PORTO "X" <ALEGRE> – RS, VILA "A"' in m.texto


def _queda(a: ImovelAvaliado, antes: str, quando: datetime = T1) -> QuedaPreco:
    return QuedaPreco(a.resultado.imovel, Decimal(antes), quando)


def test_red_flag_nova_em_imovel_novo_aparece_so_nas_red_flags() -> None:
    flag = avaliado(numero="7", achados=(GRAVAME,), estado=EstadoImovel.RED_FLAG)
    novas = {("7", Regra.GRAVAME)}
    r = montar_resumo([flag], {"7"}, [], [], novas, SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert r.novos == ()
    assert [i.motivo for i in r.red_flags] == ["red flag nova: gravame; novo na lista"]
    assert renderizar_resumo(r, None).assunto == "Radar: 1 red flag nova"


def test_red_flag_nova_em_imovel_que_caiu_aparece_so_nas_red_flags() -> None:
    flag = avaliado(
        numero="7", achados=(GRAVAME,), estado=EstadoImovel.RED_FLAG, preco=Decimal("140000.00")
    )
    novas = {("7", Regra.GRAVAME)}
    quedas = [_queda(flag, "150000.00")]
    r = montar_resumo([flag], set(), quedas, [], novas, SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert r.quedas == ()
    assert [i.motivo for i in r.red_flags] == [
        "red flag nova: gravame; caiu de R$ 150.000,00 para R$ 140.000,00"
    ]


def test_queda_em_imovel_com_red_flag_antiga_mostra_a_red_flag() -> None:
    flag = avaliado(
        numero="7", achados=(GRAVAME,), estado=EstadoImovel.RED_FLAG, preco=Decimal("140000.00")
    )
    quedas = [_queda(flag, "150000.00")]
    r = montar_resumo([flag], set(), quedas, [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert r.red_flags == ()
    assert [i.motivo for i in r.quedas] == [
        "caiu de R$ 150.000,00 para R$ 140.000,00; red flag: gravame"
    ]


def test_novo_com_red_flag_ja_conhecida_mostra_a_red_flag() -> None:
    flag = avaliado(numero="7", achados=(GRAVAME,), estado=EstadoImovel.RED_FLAG)
    r = montar_resumo([flag], {"7"}, [], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert [i.motivo for i in r.novos] == ["red flag: gravame"]


def test_queda_usa_o_primeiro_preco_da_janela_e_o_preco_atual() -> None:
    caiu = avaliado(numero="2", preco=Decimal("130000.00"))
    quedas = [_queda(caiu, "140000.00", T1 + HORA), _queda(caiu, "150000.00", T1)]
    r = montar_resumo([caiu], set(), quedas, [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    [item] = r.quedas
    assert item.motivo.startswith("caiu de R$ 150.000,00 para R$ 130.000,00;")


def test_queda_desfeita_na_janela_nao_entra() -> None:
    voltou = avaliado(numero="2", preco=Decimal("150000.00"))
    quedas = [_queda(voltou, "150000.00")]
    r = montar_resumo([voltou], set(), quedas, [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert r.quedas == () and r.vazio
    seguido = avaliado(numero="3", preco=Decimal("150000.00"), acompanhado=True)
    quedas = [_queda(seguido, "150000.00")]
    r = montar_resumo([seguido], set(), quedas, [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert r.vazio


def test_horario_sai_no_fuso_de_brasilia() -> None:
    r = montar_resumo([], set(), [], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert "Nada mudou desde 11/12/2026 07:00." in renderizar_resumo(r, None).texto
    assert DESDE.astimezone(FUSO).hour == 7


OK_ANTIGA = RegistroColeta(
    datetime(2026, 12, 11, 9, 0, tzinfo=UTC), OrigemColeta.DOWNLOAD, ResultadoColeta.SEM_MUDANCA
)


def test_saude_com_falha_diz_a_ultima_que_deu_certo() -> None:
    saude = saude_do_radar({"RS": (FALHA_302, OK_ANTIGA)}, T1)
    assert saude.alerta
    assert saude.texto == (
        "Atenção: RS: a última coleta falhou (status 302); "
        "última coleta que deu certo: 11/12/2026 06:00."
    )
    assert saude_do_radar({"RS": (FALHA_302, None)}, T1).texto == (
        "Atenção: RS: a última coleta falhou (status 302); nenhuma coleta deu certo ainda."
    )


def test_saude_com_coleta_certa_ha_mais_de_26_horas_fica_em_destaque() -> None:
    saude = saude_do_radar(
        {"RS": (OK_ANTIGA, OK_ANTIGA)}, OK_ANTIGA.iniciada_em + timedelta(hours=27)
    )
    assert saude.alerta
    assert saude.texto == (
        "Atenção: RS: a última coleta que deu certo foi em 11/12/2026 06:00, há mais de 26 horas."
    )
    r = montar_resumo([], set(), [], [], set(), saude, DESDE, ligadas=LIGADAS)
    m = renderizar_resumo(r, None)
    assert m.texto.startswith(saude.texto)
    assert f'<strong style="color:#b91c1c">{saude.texto}</strong>' in m.html


def test_saude_com_coleta_certa_recente_nao_e_alerta() -> None:
    saude = saude_do_radar(
        {"RS": (OK_ANTIGA, OK_ANTIGA)}, OK_ANTIGA.iniciada_em + timedelta(hours=25)
    )
    assert not saude.alerta
    assert saude.texto == "Última coleta: RS 11/12/2026 06:00, sem mudança."
    sem = saude_do_radar({}, T1)
    assert not sem.alerta and sem.texto == "Ainda não houve nenhuma coleta."


def test_verificacao_mostra_a_saude_em_destaque() -> None:
    saude = saude_do_radar({"RS": (FALHA_302, OK_ANTIGA)}, T1)
    m = renderizar_verificacao([avaliado(numero="1")], None, ligadas=LIGADAS, saude=saude)
    assert m.texto.startswith(saude.texto)


def test_imovel_que_voltou_mais_barato_conta_uma_vez() -> None:
    voltou = avaliado(numero="2", preco=Decimal("140000.00"))
    quedas = [_queda(voltou, "150000.00")]
    r = montar_resumo([voltou], {"2"}, quedas, [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    assert r.quedas == ()
    [item] = r.novos
    assert item.motivo.endswith("; caiu de R$ 150.000,00 para R$ 140.000,00")
    assert renderizar_resumo(r, None).assunto == "Radar: 1 novo"


FRACA = avaliar_localizacao(MEDICAO_FRACA)
PARCIAL_BOA = AvaliacaoLocalizacao(PrecisaoEndereco.NUMERO, 1, (), parcial=True, fraca=False)


def _medido(a: ImovelAvaliado, avaliacao: AvaliacaoLocalizacao) -> ImovelAvaliado:
    return replace(a, resultado=replace(a.resultado, localizacao=avaliacao))


def test_linha_de_localizacao() -> None:
    assert linha_localizacao(None) == ""
    sem_nota = AvaliacaoLocalizacao(PrecisaoEndereco.NAO_ACHADO, None, (), False, False)
    assert linha_localizacao(sem_nota) == ""
    assert linha_localizacao(FRACA) == (
        "localização: nota \u22123, fraca (provisória, ainda não calibrada)"
    )
    assert linha_localizacao(PARCIAL_BOA) == (
        "localização: nota +1, parcial (provisória, ainda não calibrada)"
    )


def test_linha_de_localizacao_calibrada(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(localizacao, "NOTA_CALIBRADA", True)
    assert linha_localizacao(FRACA) == "localização: nota \u22123, fraca"


def test_imovel_medido_traz_a_nota_e_a_atribuicao() -> None:
    novo = _medido(avaliado(numero="1"), FRACA)
    r = montar_resumo([novo], {"1"}, [], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    [item] = r.novos
    assert item.localizacao == linha_localizacao(FRACA)
    m = renderizar_resumo(r, None)
    assert item.localizacao in m.texto and ATRIBUICAO_MAPAS in m.texto
    assert "localização: nota \u22123, fraca" in m.html and "OpenStreetMap" in m.html


def test_sem_medicao_nem_linha_nem_atribuicao() -> None:
    r = montar_resumo(
        [avaliado(numero="1")], {"1"}, [], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS
    )
    m = renderizar_resumo(r, None)
    assert "localização:" not in m.texto and ATRIBUICAO_MAPAS not in m.texto
    assert "OpenStreetMap" not in m.html


def test_verificacao_mostra_a_nota() -> None:
    medido = _medido(avaliado(numero="1"), FRACA)
    m = renderizar_verificacao([medido], None, ligadas=LIGADAS, saude=SEM_COLETA)
    assert linha_localizacao(FRACA) in m.texto and ATRIBUICAO_MAPAS in m.texto


SP_OK = RegistroColeta(
    datetime(2026, 12, 12, 9, 2, tzinfo=UTC), OrigemColeta.DOWNLOAD, ResultadoColeta.NOVA_VERSAO
)
RS_OK = RegistroColeta(
    datetime(2026, 12, 12, 9, 0, tzinfo=UTC), OrigemColeta.DOWNLOAD, ResultadoColeta.SEM_MUDANCA
)


def test_saude_um_estado_falhou() -> None:
    saude = saude_do_radar({"RS": (RS_OK, RS_OK), "SP": (FALHA_302, RS_OK)}, T1)
    assert saude.alerta
    assert saude.texto.startswith("Atenção")
    assert "SP: a última coleta falhou (status 302)" in saude.texto
    assert "RS:" not in saude.texto


def test_saude_junta_os_estados_com_problema() -> None:
    saude = saude_do_radar(
        {"RS": (FALHA_302, None), "SC": (RS_OK, RS_OK), "SP": (FALHA_302, None)}, T1
    )
    assert saude.texto == (
        "Atenção: RS: a última coleta falhou (status 302); nenhuma coleta deu certo ainda. "
        "SP: a última coleta falhou (status 302); nenhuma coleta deu certo ainda."
    )


def test_saude_sem_problema_lista_cada_estado() -> None:
    saude = saude_do_radar({"RS": (RS_OK, RS_OK), "SP": (SP_OK, SP_OK)}, T1)
    assert not saude.alerta
    assert saude.texto == (
        "Última coleta: RS 12/12/2026 06:00, sem mudança; SP 12/12/2026 06:02, com mudança."
    )


def test_estado_sem_coleta_nao_entra_na_saude() -> None:
    saude = saude_do_radar({"RS": (RS_OK, RS_OK), "SP": (None, None)}, T1)
    assert saude.texto == "Última coleta: RS 12/12/2026 06:00, sem mudança."


def test_item_do_email_com_uf() -> None:
    base = avaliado(numero="1")
    imovel = replace(base.resultado.imovel, cidade="Vila Aurora", uf="SP")
    item = replace(base, resultado=replace(base.resultado, imovel=imovel))
    r = montar_resumo([item], {"1"}, [], [], set(), SEM_COLETA, DESDE, ligadas=LIGADAS)
    m = renderizar_resumo(r, None)
    assert "1 · Vila Aurora – SP, " in m.texto
    assert "Vila Aurora – SP, " in m.html


QUARTA = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
PARADA = "RS: a lista é de 24/12/2026 e não muda há 3 dias úteis ou mais; a fonte pode ter parado."


def test_saude_avisa_a_lista_parada_mesmo_com_a_coleta_em_dia() -> None:
    ok = RegistroColeta(
        QUARTA - timedelta(hours=1), OrigemColeta.DOWNLOAD, ResultadoColeta.SEM_MUDANCA
    )
    saude = saude_do_radar({"RS": (ok, ok)}, QUARTA, {"RS": "24/12/2026"})
    assert saude.alerta and saude.texto == f"Atenção: {PARADA}"
    assert not saude_do_radar({"RS": (ok, ok)}, QUARTA, {"RS": "29/12/2026"}).alerta


def test_saude_com_falha_e_lista_parada_diz_as_duas() -> None:
    falha = replace(FALHA_302, iniciada_em=QUARTA)
    texto = saude_do_radar({"RS": (falha, None)}, QUARTA, {"RS": "24/12/2026"}).texto
    assert "RS: a última coleta falhou (status 302)" in texto and PARADA in texto
