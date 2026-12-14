from decimal import Decimal
from pathlib import Path

import pytest

from radar.adapters.configuracao import (
    ConfiguracaoInvalida,
    carregar_configuracao,
    carregar_localizacao,
)
from radar.core.localizacao import PONTOS_PADRAO, Faixa, ParametrosLocalizacao
from radar.core.municipios import Municipio
from tests.fabricas import MUNICIPIOS_TESTE, TOML_VALIDO, custos, preferencias


def _escrever(tmp_path: Path, texto: str) -> Path:
    caminho = tmp_path / "preferencias.toml"
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def test_carrega_arquivo_valido(tmp_path: Path) -> None:
    resultado = carregar_configuracao(_escrever(tmp_path, TOML_VALIDO), MUNICIPIOS_TESTE)

    assert resultado == (preferencias(), custos())
    assert resultado[1].registro_percentual == Decimal("1.5")
    assert isinstance(resultado[1].registro_percentual, Decimal)


def test_arquivo_ausente(tmp_path: Path) -> None:
    caminho = tmp_path / "nao_existe.toml"

    with pytest.raises(ConfiguracaoInvalida, match="nao_existe.toml"):
        carregar_configuracao(caminho, MUNICIPIOS_TESTE)


def test_toml_malformado(tmp_path: Path) -> None:
    with pytest.raises(ConfiguracaoInvalida):
        carregar_configuracao(_escrever(tmp_path, "[preferencias"), MUNICIPIOS_TESTE)


def test_chave_desconhecida(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace("caixa_disponivel", "caixa_disponivle")

    with pytest.raises(ConfiguracaoInvalida, match="caixa_disponivle"):
        carregar_configuracao(_escrever(tmp_path, texto), MUNICIPIOS_TESTE)


def test_preco_minimo_maior_que_maximo(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace("preco_minimo = 100000", "preco_minimo = 300000")

    with pytest.raises(ConfiguracaoInvalida, match="preco_minimo"):
        carregar_configuracao(_escrever(tmp_path, texto), MUNICIPIOS_TESTE)


def test_percentual_fora_de_0_a_100(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace("percentual_financiado = 80", "percentual_financiado = 120")

    with pytest.raises(ConfiguracaoInvalida, match="percentual_financiado"):
        carregar_configuracao(_escrever(tmp_path, texto), MUNICIPIOS_TESTE)


def test_caixa_negativo(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace("caixa_disponivel = 61000", "caixa_disponivel = -1")

    with pytest.raises(ConfiguracaoInvalida, match="caixa_disponivel"):
        carregar_configuracao(_escrever(tmp_path, texto), MUNICIPIOS_TESTE)


def test_percentual_de_itbi_por_cidade_fora_de_0_a_100(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace('"Porto Alegre - RS" = 3', '"Porto Alegre - RS" = 101')

    with pytest.raises(ConfiguracaoInvalida, match="Porto Alegre"):
        carregar_configuracao(_escrever(tmp_path, texto), MUNICIPIOS_TESTE)


def test_arquivo_que_nao_e_utf8(tmp_path: Path) -> None:
    caminho = tmp_path / "preferencias.toml"
    caminho.write_bytes(TOML_VALIDO.replace("Porto Alegre", "Taquarí").encode("latin-1"))

    with pytest.raises(ConfiguracaoInvalida, match="preferencias.toml") as erro:
        carregar_configuracao(caminho, MUNICIPIOS_TESTE)

    assert "UTF-8" in str(erro.value)


def test_dinheiro_do_toml_com_tres_casas_e_recusado(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace("manutencao_mensal = 400", "manutencao_mensal = 400.000")
    assert texto != TOML_VALIDO
    with pytest.raises(ConfiguracaoInvalida, match="manutencao_mensal: .*2 casas decimais"):
        carregar_configuracao(_escrever(tmp_path, texto), MUNICIPIOS_TESTE)


# [localizacao] (plano 12): limite e pontos da nota; a tabela é opcional.
def test_sem_tabela_localizacao_devolve_none(tmp_path: Path) -> None:
    assert carregar_localizacao(_escrever(tmp_path, TOML_VALIDO)) is None


def test_tabela_localizacao_e_aceita_pelo_leitor_de_preferencias(tmp_path: Path) -> None:
    caminho = _escrever(tmp_path, TOML_VALIDO + "\n[localizacao]\nlimite = -3\n")
    assert carregar_configuracao(caminho, MUNICIPIOS_TESTE) == (preferencias(), custos())


def test_le_limite_e_pontos(tmp_path: Path) -> None:
    texto = (
        TOML_VALIDO + "\n[localizacao]\nlimite = -3\n\n[localizacao.pontos]\nenchente_dentro = 0\n"
    )
    assert carregar_localizacao(_escrever(tmp_path, texto)) == ParametrosLocalizacao(
        -3, {**PONTOS_PADRAO, Faixa.ENCHENTE_DENTRO: 0}
    )


def test_cidade_procurada_nunca_tira_ponto(tmp_path: Path) -> None:
    texto = TOML_VALIDO + "\n[localizacao]\nlimite = -2\n\n[localizacao.pontos]\ncidade_um = -1\n"
    with pytest.raises(ConfiguracaoInvalida, match="cidade procurada nunca tira ponto"):
        carregar_localizacao(_escrever(tmp_path, texto))


@pytest.mark.parametrize(
    ("trecho", "campo"),
    [
        ("limite = -30", "localizacao.limite"),
        ("limite = -2\n\n[localizacao.pontos]\nvila_dentro = -9", "localizacao.pontos.vila_dentro"),
        ("limite = -2\n\n[localizacao.pontos]\nfaixa_inventada = 1", "localizacao.pontos"),
        ("limite = -2\nlimit = 1", "localizacao.limit"),
    ],
)
def test_localizacao_invalida_aponta_o_campo(tmp_path: Path, trecho: str, campo: str) -> None:
    texto = TOML_VALIDO + f"\n[localizacao]\n{trecho}\n"
    with pytest.raises(ConfiguracaoInvalida, match=campo):
        carregar_localizacao(_escrever(tmp_path, texto))


VILA_AURORA_RS = Municipio("4399001", "Vila Aurora", "RS")
VILA_AURORA_SP = Municipio("3599001", "Vila Aurora", "SP")


def _com_estados(estados: str) -> str:
    return TOML_VALIDO.replace('RS = ["Porto Alegre"]', estados)


def test_toml_estados(tmp_path: Path) -> None:
    caminho = _escrever(tmp_path, _com_estados('RS = ["Vila Aurora"]\nSP = []'))
    prefs, _ = carregar_configuracao(caminho, MUNICIPIOS_TESTE)
    assert prefs.estados == {"RS": frozenset({VILA_AURORA_RS}), "SP": frozenset()}


def test_toml_aceita_codigo_do_ibge(tmp_path: Path) -> None:
    caminho = _escrever(tmp_path, _com_estados('SP = ["3599001"]'))
    prefs, _ = carregar_configuracao(caminho, MUNICIPIOS_TESTE)
    assert prefs.estados == {"SP": frozenset({VILA_AURORA_SP})}


def test_toml_cidade_de_outro_estado(tmp_path: Path) -> None:
    caminho = _escrever(tmp_path, _com_estados('MG = ["Vila Aurora"]'))
    with pytest.raises(
        ConfiguracaoInvalida, match="Vila Aurora: não existe em MG na lista do IBGE"
    ):
        carregar_configuracao(caminho, MUNICIPIOS_TESTE)


def test_toml_estado_desconhecido(tmp_path: Path) -> None:
    caminho = _escrever(tmp_path, _com_estados("XX = []"))
    with pytest.raises(ConfiguracaoInvalida, match="XX: estado desconhecido"):
        carregar_configuracao(caminho, MUNICIPIOS_TESTE)


def test_toml_sem_estado(tmp_path: Path) -> None:
    caminho = _escrever(tmp_path, _com_estados(""))
    with pytest.raises(ConfiguracaoInvalida, match="escolha pelo menos um estado"):
        carregar_configuracao(caminho, MUNICIPIOS_TESTE)


def test_toml_formato_antigo(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace('[preferencias.estados]\nRS = ["Porto Alegre"]\n', "").replace(
        "caixa_disponivel = 61000", 'caixa_disponivel = 61000\ncidades = ["Porto Alegre"]'
    )
    with pytest.raises(ConfiguracaoInvalida, match=r"\[preferencias\.estados\]"):
        carregar_configuracao(_escrever(tmp_path, texto), MUNICIPIOS_TESTE)


def test_itbi_por_municipio(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace('"Porto Alegre - RS" = 3', '"Vila Aurora - SP" = 2')
    _, cust = carregar_configuracao(_escrever(tmp_path, texto), MUNICIPIOS_TESTE)
    assert cust.itbi_percentual("SP", "VILA AURORA") == Decimal("2")
    assert cust.itbi_percentual("RS", "Vila Aurora") == cust.itbi_percentual_padrao


def test_itbi_de_cidade_que_nao_existe_na_uf(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace('"Porto Alegre - RS" = 3', '"Vila Aurora - MG" = 2')
    with pytest.raises(ConfiguracaoInvalida, match="Vila Aurora - MG"):
        carregar_configuracao(_escrever(tmp_path, texto), MUNICIPIOS_TESTE)
