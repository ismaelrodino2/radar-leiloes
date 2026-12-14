import pytest

from radar.core.geocodificacao import (
    Candidato,
    EnderecoLido,
    chave_cidade,
    chave_logradouro,
    distancia_m,
    escolher_ponto,
    ler_endereco,
)
from radar.core.localizacao import Ponto, PrecisaoEndereco

# 0,001 grau de latitude são cerca de 111 m.
BASE = Ponto(-51.20, -30.03)


def ao_norte(metros: float, de: Ponto = BASE) -> Ponto:
    return Ponto(de.lon, de.lat + metros / 111_195)


def test_le_rua_numero_e_ignora_complementos() -> None:
    assert ler_endereco("RUA DAS ACACIAS, N. 117, APTO 203, BLOCO B") == EnderecoLido(
        "rua das acacias", 117
    )


def test_ignora_lote_e_quadra() -> None:
    lido = ler_endereco("RUA DOS IPES, N. 15, PARTE LT 09 CHACARA 02 QD 31")
    assert lido == EnderecoLido("rua dos ipes", 15)


def test_abreviacoes_viram_nome_inteiro() -> None:
    assert ler_endereco("AV. CEL. JOAO INVENTADO, N. SN") == EnderecoLido(
        "avenida coronel joao inventado", None
    )


def test_acento_e_caixa_nao_importam() -> None:
    assert chave_logradouro("Rua São João") == chave_logradouro("R SAO JOAO")


@pytest.mark.parametrize("numero", ["N. SN", "N. S/N", "N. 0", "S/N"])
def test_sem_numero(numero: str) -> None:
    lido = ler_endereco(f"RUA X, {numero}")
    assert lido is not None
    assert lido.numero is None


@pytest.mark.parametrize(
    ("numero", "esperado"), [("N. 12A", 12), ("N. 12-B", 12), ("Nº 40", 40), ("N.300", 300)]
)
def test_numero_com_letra(numero: str, esperado: int) -> None:
    lido = ler_endereco(f"RUA X, {numero}")
    assert lido is not None
    assert lido.numero == esperado


def test_endereco_vazio() -> None:
    assert ler_endereco("") is None
    assert ler_endereco(" , N. 10") is None


def test_cidade_com_apostrofo_casa() -> None:
    assert chave_cidade("SANTANA DO LIVRAMENTO") == chave_cidade("Sant'Ana do Livramento - RS")


def test_cidade_com_apostrofo_e_espaco_casa() -> None:
    assert chave_cidade("SANT' ANA DO EXEMPLO") == chave_cidade("Sant'Ana do Exemplo")
    assert chave_cidade("SANT’ ANA DO EXEMPLO") == "santana do exemplo"


def test_cidade_com_hifen_e_acento() -> None:
    assert chave_cidade("XANGRI-LA") == chave_cidade("Xangri-lá")
    assert chave_cidade("NAO-ME-TOQUE") == chave_cidade("Não-Me-Toque")


def test_chave_cidade_qualquer_uf() -> None:
    assert chave_cidade("Vila Aurora - SP") == chave_cidade("Vila Aurora - RS") == "vila aurora"
    assert chave_cidade("Xangri-lá") == "xangri la"


def test_distancia_de_um_milesimo_de_grau() -> None:
    assert 110 < distancia_m(Ponto(-51.2, -30.0), Ponto(-51.2, -30.001)) < 112


def test_numero_exato_no_bairro() -> None:
    longe = Ponto(-51.1, -30.2)
    c = [Candidato(117, "centro", BASE), Candidato(117, "outro bairro", longe)]
    assert escolher_ponto(117, "Centro", c) == (PrecisaoEndereco.NUMERO, BASE)


def test_numero_exato_sem_bairro_que_bata_usa_a_cidade() -> None:
    c = [Candidato(117, "centro", BASE), Candidato(119, "centro", ao_norte(20))]
    assert escolher_ponto(117, "BAIRRO DESCONHECIDO", c) == (PrecisaoEndereco.NUMERO, BASE)


def test_rua_repetida_longe_sem_bairro_nao_acha() -> None:
    c = [
        Candidato(10, "loteamento a", Ponto(-51.20, -30.03)),
        Candidato(10, "loteamento b", Ponto(-51.25, -30.10)),
    ]
    assert escolher_ponto(10, "bairro que nao existe", c) == (PrecisaoEndereco.NAO_ACHADO, None)


def test_numero_vizinho_da_mesma_paridade() -> None:
    c = [Candidato(220, "centro", BASE), Candidato(121, "centro", ao_norte(50))]
    assert escolher_ponto(120, "centro", c) == (PrecisaoEndereco.NUMERO_VIZINHO, BASE)


def test_numero_vizinho_a_mais_de_cem_nao_vale() -> None:
    c = [Candidato(223, "centro", BASE)]
    precisao, ponto = escolher_ponto(121, "centro", c)
    assert precisao is PrecisaoEndereco.RUA
    assert ponto == BASE


def test_numero_vizinho_empate_fica_com_o_menor() -> None:
    c = [Candidato(110, "centro", ao_norte(100)), Candidato(130, "centro", BASE)]
    assert escolher_ponto(120, "centro", c) == (PrecisaoEndereco.NUMERO_VIZINHO, ao_norte(100))


def test_sem_numero_rua_curta_usa_o_ponto_medio() -> None:
    c = [Candidato(10, "centro", BASE), Candidato(20, "centro", ao_norte(200))]
    precisao, ponto = escolher_ponto(None, "centro", c)
    assert precisao is PrecisaoEndereco.RUA
    assert ponto is not None
    assert distancia_m(ponto, ao_norte(100)) < 1


def test_rua_comprida_nao_acha() -> None:
    c = [Candidato(10, "centro", BASE), Candidato(2000, "centro", ao_norte(700))]
    assert escolher_ponto(None, "centro", c) == (PrecisaoEndereco.NAO_ACHADO, None)


def test_numero_sem_exato_nem_vizinho_cai_para_rua() -> None:
    c = [Candidato(1000, "centro", BASE), Candidato(1002, "centro", ao_norte(10))]
    precisao, _ = escolher_ponto(15, "centro", c)
    assert precisao is PrecisaoEndereco.RUA


def test_sem_candidatos() -> None:
    assert escolher_ponto(10, "centro", []) == (PrecisaoEndereco.NAO_ACHADO, None)
