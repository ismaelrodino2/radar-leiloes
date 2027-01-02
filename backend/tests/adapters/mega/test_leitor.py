from dataclasses import replace
from datetime import datetime
from decimal import Decimal

import pytest

from radar.adapters.mega.leitor import (
    LoteIncompleto,
    PaginaDesconhecida,
    ler_lista,
    ler_lote,
)
from radar.core.edital import FUSO
from radar.core.imovel import FonteImovel, Modalidade
from radar.core.lote import DadosLote
from tests import mega_exemplos as ex
from tests.mega_exemplos import cartao, pagina_lista, pagina_lote

DATA = datetime(2027, 1, 12, 11, 50, tzinfo=FUSO)


def test_lista_traz_o_que_decide_abrir_o_lote() -> None:
    pagina = ler_lista(pagina_lista([cartao(1)], total=60, paginas=2))
    assert (pagina.total, pagina.paginas) == (60, 2)
    [item] = pagina.itens
    assert item.numero == "MEGA-1"
    assert item.link == ex.link(1)  # sem o rastreio (utm) do site
    assert (item.categoria, item.uf, item.cidade) == ("apartamentos", "RS", "Porto Alegre")
    assert item.lance == Decimal("117800.00") and item.leilao_em == DATA


def test_lote_sem_lance_na_lista_e_so_contado() -> None:
    pagina = ler_lista(pagina_lista([cartao(1, lance=None), cartao(2)]))
    assert [i.numero for i in pagina.itens] == ["MEGA-2"]
    assert pagina.sem_lance == 1


def test_lista_vazia_de_verdade_e_pagina_que_nao_e_a_lista() -> None:
    assert ler_lista(pagina_lista([])).total == 0
    with pytest.raises(PaginaDesconhecida):
        ler_lista("<html><body>Verifique se você é humano</body></html>")


def _ler(html: str, **campos: object) -> tuple[object, DadosLote]:
    [item] = ler_lista(pagina_lista([cartao(1)])).itens
    imovel = ler_lote(html, replace(item, **campos))  # type: ignore[arg-type]
    assert imovel.lote is not None
    return imovel, imovel.lote


def test_lote_completo() -> None:
    [item] = ler_lista(pagina_lista([cartao(1)])).itens
    imovel = ler_lote(pagina_lote(1), item)
    assert (imovel.numero, imovel.fonte) == ("MEGA-1", FonteImovel.MEGA)
    assert (imovel.uf, imovel.cidade, imovel.bairro) == ("RS", "Porto Alegre", "Centro")
    assert imovel.endereco == "Rua Exemplo, N. 10"
    assert imovel.preco == Decimal("147250.00")  # o valor alvo, não o lance
    assert imovel.avaliacao == Decimal("155000.00") and imovel.desconto == Decimal("5.00")
    assert imovel.modalidade is Modalidade.LEILAO_CONDICIONADO
    assert imovel.aceita_financiamento
    assert imovel.lote == DadosLote(
        tipo="Apartamento",
        lance_inicial=Decimal("117800.00"),
        valor_alvo=Decimal("147250.00"),
        leilao_em=DATA,
        ocupado=False,
        vendedor_quita_dividas=True,
        financiamento_minimo=Decimal("60000.00"),
        venda_condicional=True,
        area_privativa=Decimal("38.17"),
        vagas=1,
        link_matricula=("https://cdn1.megaleiloes.com.br/batches/1/megaleiloes_matricula_X1.pdf"),
    )


def test_cpf_e_contribuinte_nunca_saem_do_leitor() -> None:
    html = pagina_lote(
        clausulas=["b. DEVEDOR CPF 11122233396 E CNPJ 11.222.333/0001-81, CPF: 444.555.666-77."]
    )
    imovel, _ = _ler(html)
    texto = repr(imovel)
    for proibido in ("111.222", "11122233396", "444.555", "0001-81", "Contribuinte"):
        assert proibido not in texto
    assert "Matrícula(s): 1.234" in texto


@pytest.mark.parametrize(
    ("ocupacao", "esperado"),
    [("DESOCUPADO", False), ("OCUPADO", True), (None, None), ("EM VERIFICAÇÃO", None)],
)
def test_ocupacao(ocupacao: str | None, esperado: bool | None) -> None:
    # O aviso fixo "Para imóveis DESOCUPADOS" e o edital da página não contam.
    assert _ler(pagina_lote(ocupacao=ocupacao))[1].ocupado is esperado


def test_sem_valor_alvo_vale_o_lance() -> None:
    imovel, lote = _ler(pagina_lote(valor_alvo=None))
    assert lote.valor_alvo is None
    assert imovel.preco == lote.lance_inicial == Decimal("117800.00")  # type: ignore[attr-defined]


@pytest.mark.parametrize("campo", ["avaliacao", "local"])
def test_lote_sem_o_essencial_nao_e_inventado(campo: str) -> None:
    html = pagina_lote(avaliacao=None) if campo == "avaliacao" else pagina_lote(local="Centro")
    with pytest.raises(LoteIncompleto):
        _ler(html)


@pytest.mark.parametrize(
    ("alvo", "categoria", "aceita"),
    [
        ("89.999,99", "casas", False),
        ("90.000,00", "casas", True),
        ("90.000,00", "apartamentos", True),
        ("200.000,00", "imoveis-comerciais", False),
        ("200.000,00", "terrenos-e-lotes", False),
    ],
)
def test_financiamento(alvo: str, categoria: str, aceita: bool) -> None:
    imovel, lote = _ler(pagina_lote(valor_alvo=alvo), categoria=categoria)
    assert imovel.aceita_financiamento is aceita  # type: ignore[attr-defined]
    assert (lote.financiamento_minimo is not None) is aceita


def test_limites_do_financiamento_vem_da_pagina() -> None:
    pagamento = ex.PAGAMENTO.replace("90.000,00", "150.000,00").replace("60.000,00", "80.000,00")
    imovel, _ = _ler(pagina_lote(pagamento=pagamento))
    assert not imovel.aceita_financiamento  # type: ignore[attr-defined]
    imovel, lote = _ler(pagina_lote(pagamento=pagamento, valor_alvo="150.000,00"))
    assert lote.financiamento_minimo == Decimal("80000.00")


def test_pagamento_que_o_radar_nao_reconhece_nao_vira_financiamento() -> None:
    imovel, _ = _ler(pagina_lote(pagamento="Somente à vista."))
    assert not imovel.aceita_financiamento  # type: ignore[attr-defined]


CASA = "Casa 90 m² - Centro - Porto Alegre - RS"


@pytest.mark.parametrize(
    ("campos", "quita"),
    [
        ({"clausulas": [ex.QUITA_OS_DOIS]}, True),
        ({"clausulas": [ex.QUITA_IPTU]}, False),  # apartamento tem condomínio
        ({"clausulas": [ex.QUITA_IPTU], "titulo": CASA}, True),
        ({"clausulas": [ex.QUITA_IPTU], "titulo": "Casa em Condomínio 90 m²"}, False),
        ({"clausulas": [ex.QUITA_IPTU], "titulo": CASA, "condominio": "186,00"}, False),
        ({"clausulas": []}, False),
        ({"clausulas": ["b. OS DÉBITOS DE IPTU SERÃO DO ARREMATANTE."], "titulo": CASA}, False),
    ],
)
def test_dividas(campos: dict[str, object], quita: bool) -> None:
    categoria = "casas" if "Casa" in str(campos.get("titulo", "")) else "apartamentos"
    html = pagina_lote(**campos)  # type: ignore[arg-type]
    assert _ler(html, categoria=categoria)[1].vendedor_quita_dividas is quita


def test_acao_judicial() -> None:
    acao = "b. AÇÃO JUDICIAL - REVISIONAL - PROC. Nº 1 EM TRÂMITE NA VARA CÍVEL DE TESTE;"
    cargo = (
        "c. FICARÃO A CARGO DO ARREMATANTE: TODAS AS PROVIDÊNCIAS, RISCOS E CUSTAS: (I) À "
        "DESOCUPAÇÃO; (II) DECORRENTES DA AÇÃO JUDICIAL EM TRÂMITE."
    )
    so_citada = _ler(pagina_lote(clausulas=[acao, ex.QUITA_OS_DOIS]))[1]
    assert so_citada.acao_judicial and not so_citada.acao_por_conta_do_comprador
    do_comprador = _ler(pagina_lote(clausulas=[acao, cargo]))[1]
    assert do_comprador.acao_judicial and do_comprador.acao_por_conta_do_comprador
    nenhuma = _ler(pagina_lote())[1]
    assert not nenhuma.acao_judicial and not nenhuma.acao_por_conta_do_comprador


def test_dados_do_lote_vao_e_voltam_do_json() -> None:
    lote = _ler(pagina_lote())[1]
    assert DadosLote.de_json(lote.para_json()) == lote
    vazio = _ler(pagina_lote(valor_alvo=None, ocupacao=None, vagas=None, pagamento=""))[1]
    assert DadosLote.de_json(vazio.para_json()) == vazio


def test_endereco_sem_bairro_nao_perde_o_lote() -> None:
    [item] = ler_lista(pagina_lista([cartao(1)])).itens
    imovel = ler_lote(pagina_lote(1, local="Rua Exemplo, Porto Alegre, RS"), item)
    assert (imovel.endereco, imovel.bairro) == ("Rua Exemplo", "não informado")
    with pytest.raises(LoteIncompleto):  # "Centro" não é a cidade do lote: falta alguma coisa
        ler_lote(pagina_lote(1, local="Rua Exemplo, Centro, RS"), item)
