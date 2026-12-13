from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from radar.core.achados import Informativo
from radar.core.edital import DadosEdital, leilao_encerrado, ler_edital
from tests.editais import EDITAL_COMPLETO, EDITAL_SO_2O_LEILAO

SP = ZoneInfo("America/Sao_Paulo")


def test_le_edital_completo() -> None:
    d = ler_edital(EDITAL_COMPLETO)
    assert d == DadosEdital(
        datetime(2027, 1, 15, 10, 0, tzinfo=SP),
        datetime(2027, 1, 29, 10, 0, tzinfo=SP),
        "https://leiloeiro-exemplo.com.br",
        "LEILOEIRO EXEMPLO",
    )


def test_campo_ausente_fica_none() -> None:
    d = ler_edital(EDITAL_SO_2O_LEILAO)
    assert d.data_1o_leilao is None and d.data_2o_leilao is not None
    assert d.site_leilao is None


def test_leilao_encerrado() -> None:
    d = ler_edital(EDITAL_COMPLETO)
    assert leilao_encerrado(d, datetime(2027, 2, 1, tzinfo=SP))
    assert not leilao_encerrado(d, datetime(2027, 1, 20, tzinfo=SP))
    assert not leilao_encerrado(ler_edital(EDITAL_SO_2O_LEILAO), datetime(2030, 1, 1, tzinfo=SP))
    so_1o = DadosEdital(datetime(2027, 1, 15, 10, 0, tzinfo=SP), None, None, None)
    assert not leilao_encerrado(so_1o, datetime(2030, 1, 1, tzinfo=SP))


def test_texto_sem_nada_reconhecivel() -> None:
    assert ler_edital("Documento qualquer.") == DadosEdital(None, None, None, None)


@pytest.mark.parametrize(
    ("linha", "esperado"),
    [
        ("1º LEILÃO: 15/01/2027 às 10h30", datetime(2027, 1, 15, 10, 30, tzinfo=SP)),
        ("1° Leilão - 15/01/2027, às 9h", datetime(2027, 1, 15, 9, 0, tzinfo=SP)),
        ("1o leilão em 15 de Março de 2027, 14:00 horas", datetime(2027, 3, 15, 14, 0, tzinfo=SP)),
        (
            "1º LEILÃO - DATA e HORÁRIO:\n15/01/2027, às 10:00h.",
            datetime(2027, 1, 15, 10, tzinfo=SP),
        ),
    ],
)
def test_formatos_de_data_e_hora(linha: str, esperado: datetime) -> None:
    assert ler_edital(linha).data_1o_leilao == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "1º LEILÃO: 15/01/2027.",  # data sem horário
        "1º LEILÃO: 32/01/2027 às 10:00h.",  # dia que não existe
        "1º LEILÃO: 15/01/2027 às 25:00h.",  # hora que não existe
        "1º LEILÃO: 15/01/2027 às 10:00h.\n1º Leilão: 16/01/2027 às 10:00h.",  # datas diferentes
    ],
)
def test_data_duvidosa_fica_none(texto: str) -> None:
    assert ler_edital(texto).data_1o_leilao is None


def test_site_fica_como_escrito_no_edital() -> None:
    d = ler_edital("1.5 – Site do Leiloeiro: www.leiloeiro-exemplo.com.br.\n")
    assert d.site_leilao == "www.leiloeiro-exemplo.com.br"


def test_mesmo_site_escrito_de_jeitos_diferentes_vale() -> None:
    texto = (
        "LOCAL DA SESSÃO DO LEILÃO: No site www.leiloeiro-exemplo.com.br\n"
        "1.5 – Site do Leiloeiro: https://leiloeiro-exemplo.com.br/\n"
    )
    assert ler_edital(texto).site_leilao == "www.leiloeiro-exemplo.com.br"


def test_sites_diferentes_ficam_none() -> None:
    texto = (
        "1.5 – Site do Leiloeiro: www.leiloeiro-exemplo.com.br\n"
        "no site do leiloeiro www.outro-exemplo.com.br\n"
    )
    assert ler_edital(texto).site_leilao is None


def test_email_e_numero_de_item_nao_sao_site() -> None:
    texto = (
        "site do leiloeiro: ver 1.5 ou escrever para contato@leiloeiro-exemplo.com.br\n"
        "1.3 – Local da Sessão do Leilão: ver o endereço eletrônico abaixo\n"
    )
    assert ler_edital(texto).site_leilao is None


def test_leiloeiro_so_com_rotulo_e_dois_pontos() -> None:
    assert ler_edital("Quem conduz é um leiloeiro oficial escolhido pelo banco.").leiloeiro is None
    assert ler_edital("Leiloeira Oficial: LEILOEIRA EXEMPLO\n").leiloeiro == "LEILOEIRA EXEMPLO"


def test_leiloeiros_diferentes_ou_nome_estranho_ficam_none() -> None:
    texto = "LEILOEIRO(A) OFICIAL: LEILOEIRO EXEMPLO\n1.4 – Leiloeiro Oficial: OUTRO EXEMPLO\n"
    assert ler_edital(texto).leiloeiro is None
    assert ler_edital("Leiloeiro Oficial: EXEMPLO CPF 000.000.000-00\n").leiloeiro is None


def test_informativo_leilao_encerrado() -> None:
    assert Informativo.LEILAO_ENCERRADO.value == "leilão encerrado, aguardando atualização da Caixa"


def test_dados_viram_json_e_voltam_iguais() -> None:
    d = ler_edital(EDITAL_COMPLETO)
    guardado = d.para_json()
    assert guardado["site_leilao"] == "https://leiloeiro-exemplo.com.br"
    assert DadosEdital.de_json(guardado) == d
    vazio = DadosEdital(None, None, None, None)
    assert DadosEdital.de_json(vazio.para_json()) == vazio
