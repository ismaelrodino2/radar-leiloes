import pytest

from radar.core.geocodificacao import (
    EnderecoLido,
    ResultadoGeocoder,
    chave_cidade,
    chave_logradouro,
    ler_endereco,
    precisao_do_geocoder,
)
from radar.core.localizacao import Ponto, PrecisaoEndereco

BASE = Ponto(-51.20, -30.03)
OUTRO = Ponto(-51.25, -30.10)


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


def _resultado(
    ponto: Ponto = BASE,
    rua: bool = False,
    numero_casa: str | None = None,
    cidade: str = "Porto Alegre",
    uf: str | None = "RS",
    bairro: str = "",
) -> ResultadoGeocoder:
    return ResultadoGeocoder(
        ponto, rua, numero_casa, (chave_cidade(cidade),), uf, (chave_cidade(bairro),)
    )


def _precisao(
    resultados: list[ResultadoGeocoder], numero: int | None = 117, bairro: str = "Centro"
) -> tuple[PrecisaoEndereco, Ponto | None]:
    return precisao_do_geocoder(numero, "RS", "PORTO ALEGRE", bairro, resultados)


def test_casa_com_o_numero_pedido_e_pelo_numero() -> None:
    assert _precisao([_resultado(numero_casa="117")]) == (PrecisaoEndereco.NUMERO, BASE)


def test_numero_dentro_de_uma_faixa_de_numeros() -> None:
    assert _precisao([_resultado(numero_casa="115;117")]) == (PrecisaoEndereco.NUMERO, BASE)


def test_rua_sem_o_numero_e_pela_rua() -> None:
    assert _precisao([_resultado(rua=True)]) == (PrecisaoEndereco.RUA, BASE)


def test_endereco_sem_numero_que_acha_a_rua() -> None:
    assert _precisao([_resultado(rua=True)], numero=None) == (PrecisaoEndereco.RUA, BASE)


def test_predio_com_outro_numero_nao_e_achado() -> None:
    assert _precisao([_resultado(numero_casa="300")]) == (PrecisaoEndereco.NAO_ACHADO, None)


def test_bairro_ou_cidade_sozinhos_nao_sao_achados() -> None:
    assert _precisao([_resultado()]) == (PrecisaoEndereco.NAO_ACHADO, None)


def test_outro_estado_nunca_vale() -> None:
    resultados = [_resultado(numero_casa="117", uf="SC")]
    assert _precisao(resultados) == (PrecisaoEndereco.NAO_ACHADO, None)


def test_outra_cidade_nunca_vale() -> None:
    resultados = [_resultado(numero_casa="117", cidade="Canoas")]
    assert _precisao(resultados) == (PrecisaoEndereco.NAO_ACHADO, None)


def test_pula_o_resultado_de_outra_cidade() -> None:
    resultados = [_resultado(OUTRO, numero_casa="117", cidade="Canoas"), _resultado(rua=True)]
    assert _precisao(resultados) == (PrecisaoEndereco.RUA, BASE)


def test_numero_ganha_da_rua() -> None:
    resultados = [_resultado(OUTRO, rua=True), _resultado(numero_casa="117")]
    assert _precisao(resultados) == (PrecisaoEndereco.NUMERO, BASE)


def test_rua_no_bairro_do_imovel_ganha() -> None:
    resultados = [
        _resultado(OUTRO, rua=True, bairro="Sarandi"),
        _resultado(rua=True, bairro="Centro"),
    ]
    assert _precisao(resultados) == (PrecisaoEndereco.RUA, BASE)


def test_sem_resultados() -> None:
    assert _precisao([]) == (PrecisaoEndereco.NAO_ACHADO, None)
