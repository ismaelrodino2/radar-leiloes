from decimal import Decimal

import pytest

from radar.adapters.csv_caixa import CsvInvalido, ler_csv_caixa, ler_numero_br, modalidade_de_texto
from radar.core.imovel import Modalidade
from tests.fabricas import LINHA_OK, montar_csv


def test_le_imovel_com_campos_limpos() -> None:
    leitura = ler_csv_caixa(montar_csv(LINHA_OK))

    assert len(leitura.imoveis) == 1
    item = leitura.imoveis[0]
    assert item.numero == "1000000000001"
    assert item.cidade == "PORTO ALEGRE"
    assert item.bairro == "SÃO JOÃO"
    assert item.preco == Decimal("150000.00")
    assert item.avaliacao == Decimal("187500.00")
    assert item.desconto == Decimal("20.00")
    assert item.aceita_financiamento is True
    assert item.modalidade is Modalidade.VENDA_DIRETA_ONLINE
    assert leitura.ignoradas == 0
    assert leitura.data_geracao == "11/12/2026"


def test_numero_br() -> None:
    assert ler_numero_br(" 1.316.368,95 ") == Decimal("1316368.95")
    assert ler_numero_br("0,00") == Decimal("0.00")
    with pytest.raises(ValueError):
        ler_numero_br("abc")


@pytest.mark.parametrize(
    ("texto", "esperada"),
    [
        ("Leilão SFI - Edital Único", Modalidade.LEILAO_SFI),
        ("Licitação Aberta", Modalidade.LICITACAO_ABERTA),
        ("Venda Online", Modalidade.VENDA_ONLINE),
        (" Venda Direta Online ", Modalidade.VENDA_DIRETA_ONLINE),
        ("Leilão Judicial", Modalidade.DESCONHECIDA),
    ],
)
def test_modalidades(texto: str, esperada: Modalidade) -> None:
    assert modalidade_de_texto(texto) is esperada


def test_financiamento_nao() -> None:
    leitura = ler_csv_caixa(montar_csv(LINHA_OK.replace(";Sim;", ";Não;")))

    assert leitura.imoveis[0].aceita_financiamento is False


def test_linha_quebrada_e_pulada_e_contada() -> None:
    conteudo = montar_csv(
        LINHA_OK,
        "1000000000002 ;RS ;CANOAS",
        LINHA_OK.replace("150.000,00", "abc"),
    )

    leitura = ler_csv_caixa(conteudo)

    assert len(leitura.imoveis) == 1
    assert leitura.ignoradas == 2


def test_linha_vazia_no_fim_nao_conta() -> None:
    leitura = ler_csv_caixa(montar_csv(LINHA_OK, " ;;;;;;;;;;;"))

    assert leitura.ignoradas == 0


def test_arquivo_que_nao_e_o_csv_da_caixa() -> None:
    with pytest.raises(CsvInvalido):
        ler_csv_caixa(b"<html><body>Aguarde</body></html>")


def test_csv_real_comeca_com_linha_em_branco() -> None:
    leitura = ler_csv_caixa(b"\n" + montar_csv(LINHA_OK))

    assert len(leitura.imoveis) == 1
    assert leitura.data_geracao == "11/12/2026"


@pytest.mark.parametrize(
    "linha_ruim",
    [
        LINHA_OK.replace(";20.00;", ";NaN;"),
        LINHA_OK.replace(";20.00;", ";Infinity;"),
        LINHA_OK.replace("150.000,00", "NaN"),
    ],
)
def test_numero_nao_finito_e_ignorado_e_contado(linha_ruim: str) -> None:
    leitura = ler_csv_caixa(montar_csv(LINHA_OK, linha_ruim))

    assert len(leitura.imoveis) == 1
    assert leitura.ignoradas == 1


def test_uf_unica_do_csv() -> None:
    assert ler_csv_caixa(montar_csv(LINHA_OK)).uf == "RS"
    assert ler_csv_caixa(montar_csv()).uf is None


def test_csv_duas_ufs() -> None:
    outra = LINHA_OK.replace("1000000000001", "1000000000002").replace(";RS ;", ";SP ;")
    with pytest.raises(CsvInvalido, match="mais de um estado: RS, SP"):
        ler_csv_caixa(montar_csv(LINHA_OK, outra))
