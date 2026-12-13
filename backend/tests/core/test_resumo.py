from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from radar.core.estado import EstadoImovel
from radar.core.historico import EventoHistorico, QuedaPreco, RegistroHistorico
from radar.core.imovel import Modalidade
from radar.core.regras import Regra
from radar.core.resumo import (
    montar_resumo,
    renderizar_resumo,
    renderizar_verificacao,
    ultima_rodada,
)
from radar.core.textos import ROTULO_REGRA
from tests.fabricas import HORA, avaliado

T1 = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
DESDE = datetime(2026, 12, 11, 7, 0).astimezone()
LIGADAS = frozenset(Regra)
GRAVAME = Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA)


def test_nada_mudou_vira_uma_linha_com_saude() -> None:
    coleta = RegistroColeta(T1, OrigemColeta.DOWNLOAD, ResultadoColeta.FALHA, status_http=302)
    m = renderizar_resumo(
        montar_resumo([], set(), [], [], set(), coleta, DESDE, ligadas=LIGADAS), None
    )
    assert m.assunto == "Radar: nada mudou"
    assert "Nada mudou desde 11/12/2026 07:00." in m.texto
    assert "Atenção: a última coleta falhou (status 302)." in m.texto
    assert "Estudo e triagem, não assessoria jurídica nem financeira." in m.texto
    assert "Desconto sobre a avaliação do banco; confira o valor de mercado." in m.texto


def test_saude_da_coleta_sem_mudanca() -> None:
    coleta = RegistroColeta(
        datetime(2026, 12, 12, 6, 0).astimezone(),
        OrigemColeta.DOWNLOAD,
        ResultadoColeta.SEM_MUDANCA,
    )
    r = montar_resumo([], set(), [], [], set(), coleta, DESDE, ligadas=LIGADAS)
    assert "Última coleta: 12/12/2026 06:00, sem mudança." in renderizar_resumo(r, None).texto


def test_novos_e_quedas_com_contagem_no_assunto() -> None:
    novo = avaliado(numero="1")
    caiu = avaliado(numero="2", preco=Decimal("140000.00"))
    queda = QuedaPreco(caiu.resultado.imovel, Decimal("150000.00"), T1)
    r = montar_resumo([novo, caiu], {"1"}, [queda], [], set(), None, DESDE, ligadas=LIGADAS)
    assert [i.numero for i in r.novos] == ["1"]
    assert [i.numero for i in r.quedas] == ["2"]
    assert renderizar_resumo(r, None).assunto == "Radar: 1 novo, 1 queda de preço"


def test_item_traz_cidade_bairro_preco_caixa_motivo_e_link() -> None:
    sfi = avaliado(
        numero="1", modalidade=Modalidade.LEILAO_SFI, bairro="CENTRO", preco=Decimal("120000.00")
    )
    r = montar_resumo([sfi], {"1"}, [], [], set(), None, DESDE, ligadas=LIGADAS)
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
    r = montar_resumo([caiu], set(), [queda], [], set(), None, DESDE, ligadas=LIGADAS)
    assert r.quedas == ()
    assert r.acompanhados[0].motivo == "caiu de R$ 150.000,00 para R$ 140.000,00"


def test_acompanhado_que_saiu_da_lista() -> None:
    saiu = avaliado(numero="4", acompanhado=True, passou=False, estado=EstadoImovel.SAIU_DA_LISTA)
    registro = RegistroHistorico(T1, EventoHistorico.SAIU, saiu.resultado.imovel)
    r = montar_resumo([saiu], set(), [], [registro], set(), None, DESDE, ligadas=LIGADAS)
    assert r.sairam == () and r.acompanhados[0].motivo == "saiu da lista"


def test_saiu_so_conta_de_quem_passava() -> None:
    passava = avaliado(numero="5", estado=EstadoImovel.SAIU_DA_LISTA)
    fora = avaliado(numero="6", passou=False, estado=EstadoImovel.SAIU_DA_LISTA)
    registros = [
        RegistroHistorico(T1, EventoHistorico.SAIU, a.resultado.imovel) for a in (passava, fora)
    ]
    r = montar_resumo([passava, fora], set(), [], registros, set(), None, DESDE, ligadas=LIGADAS)
    assert [i.numero for i in r.sairam] == ["5"]
    assert renderizar_resumo(r, None).assunto == "Radar: 1 saiu da lista"


def test_red_flag_nova_com_a_regra_no_motivo() -> None:
    flag = avaliado(numero="7", achados=(GRAVAME,), estado=EstadoImovel.RED_FLAG)
    r = montar_resumo([flag], set(), [], [], {"7"}, None, DESDE, ligadas=LIGADAS)
    assert [i.motivo for i in r.red_flags] == ["red flag nova: gravame"]
    seguido = avaliado(numero="8", acompanhado=True, achados=(GRAVAME,))
    r = montar_resumo([seguido], set(), [], [], {"8"}, None, DESDE, ligadas=LIGADAS)
    assert r.red_flags == () and r.acompanhados[0].motivo == "red flag nova: gravame"


def test_quem_nao_passa_nao_entra() -> None:
    fora = avaliado(numero="3", passou=False)
    assert montar_resumo([fora], {"3"}, [], [], set(), None, DESDE, ligadas=LIGADAS).vazio


def test_ordem_das_secoes_no_texto() -> None:
    seguido = avaliado(numero="1", acompanhado=True)
    novo = avaliado(numero="2")
    caiu = avaliado(numero="3", preco=Decimal("140000.00"))
    queda = QuedaPreco(caiu.resultado.imovel, Decimal("150000.00"), T1)
    flag = avaliado(numero="4", achados=(GRAVAME,))
    saiu = avaliado(numero="5", estado=EstadoImovel.SAIU_DA_LISTA)
    registro = RegistroHistorico(T1, EventoHistorico.SAIU, saiu.resultado.imovel)
    r = montar_resumo(
        [seguido, novo, caiu, flag, saiu],
        {"1", "2"},
        [queda],
        [registro],
        {"4"},
        None,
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
    r = montar_resumo([novo], {"1"}, [], [], set(), None, DESDE, ligadas=LIGADAS)
    m = renderizar_resumo(r, "http://radar.localhost/")
    assert "VILA &lt;A&gt; &amp; CIA" in m.html and "VILA <A> & CIA" in m.texto
    assert 'href="http://radar.localhost/"' in m.html


def test_sem_link_do_radar_explica_o_icone() -> None:
    r = montar_resumo([], set(), [], [], set(), None, DESDE, ligadas=LIGADAS)
    assert "clique no ícone do Radar no Chrome" in renderizar_resumo(r, None).texto


def test_verificacao_sob_demanda() -> None:
    avaliados = [avaliado(numero=str(n)) for n in range(1, 6)]
    m = renderizar_verificacao(avaliados, None, ligadas=LIGADAS)
    assert m.assunto == "Radar: resultado da verificação (5 imóveis)"
    assert "Estudo e triagem, não assessoria jurídica nem financeira." in m.texto
    assert renderizar_verificacao(avaliados[:1], None, ligadas=LIGADAS).assunto == (
        "Radar: resultado da verificação (1 imóvel)"
    )


def test_ultima_rodada() -> None:
    hs = [T1, T1 + timedelta(minutes=5), T1 + HORA, T1 + HORA + timedelta(minutes=8)]
    assert ultima_rodada(hs) == (T1 + HORA, T1 + HORA + timedelta(minutes=8))
    assert ultima_rodada([]) is None


def test_todo_regra_tem_rotulo() -> None:
    assert set(ROTULO_REGRA) == set(Regra)


def test_coleta_que_falhou_aparece_no_topo_em_destaque() -> None:
    coleta = RegistroColeta(T1, OrigemColeta.DOWNLOAD, ResultadoColeta.FALHA, status_http=302)
    novo = avaliado(numero="1")
    for entraram, avaliados in (({"1"}, [novo]), (set(), [])):
        r = montar_resumo(avaliados, entraram, [], [], set(), coleta, DESDE, ligadas=LIGADAS)
        m = renderizar_resumo(r, None)
        falha = "Atenção: a última coleta falhou (status 302)."
        assert m.texto.startswith(falha)
        assert m.texto.count(falha) == 1
        topo = m.html.index(f'<strong style="color:#b91c1c">{falha}</strong>')
        assert topo < m.html.index("<ul>" if entraram else "Nada mudou")


def test_queda_mostra_a_queda_e_depois_o_motivo() -> None:
    caiu = avaliado(numero="2", preco=Decimal("140000.00"))
    queda = QuedaPreco(caiu.resultado.imovel, Decimal("150000.00"), T1)
    r = montar_resumo([caiu], set(), [queda], [], set(), None, DESDE, ligadas=LIGADAS)
    assert r.quedas[0].motivo.startswith("caiu de R$ 150.000,00 para R$ 140.000,00; cabe no seu")


def test_verificacao_motivo_de_cada_item() -> None:
    flag = avaliado(numero="1", achados=(GRAVAME,), estado=EstadoImovel.RED_FLAG)
    bom = avaliado(numero="2")
    ocupado = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.PAGINA)
    fora = avaliado(numero="3", passou=False)
    fora_com_alerta = avaliado(numero="4", passou=False, achados=(ocupado,))
    ligadas = LIGADAS - {Regra.OCUPADO}
    m = renderizar_verificacao([flag, bom, fora, fora_com_alerta], None, ligadas=ligadas)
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
    r = montar_resumo([novo], {"1"}, [], [], set(), None, DESDE, ligadas=LIGADAS)
    m = renderizar_resumo(r, None)
    assert "PORTO &quot;X&quot; &lt;ALEGRE&gt;" in m.html and "VILA &quot;A&quot;" in m.html
    assert 'href="https://exemplo.test/a?x=1&amp;y=&quot;2&quot;"' in m.html
    assert 'PORTO "X" <ALEGRE>, VILA "A"' in m.texto
