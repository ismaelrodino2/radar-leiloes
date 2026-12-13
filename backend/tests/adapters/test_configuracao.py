from decimal import Decimal
from pathlib import Path

import pytest

from radar.adapters.configuracao import ConfiguracaoInvalida, carregar_configuracao
from tests.fabricas import TOML_VALIDO, custos, preferencias


def _escrever(tmp_path: Path, texto: str) -> Path:
    caminho = tmp_path / "preferencias.toml"
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def test_carrega_arquivo_valido(tmp_path: Path) -> None:
    resultado = carregar_configuracao(_escrever(tmp_path, TOML_VALIDO))

    assert resultado == (preferencias(), custos())
    assert resultado[1].registro_percentual == Decimal("1.5")
    assert isinstance(resultado[1].registro_percentual, Decimal)


def test_arquivo_ausente(tmp_path: Path) -> None:
    caminho = tmp_path / "nao_existe.toml"

    with pytest.raises(ConfiguracaoInvalida, match="nao_existe.toml"):
        carregar_configuracao(caminho)


def test_toml_malformado(tmp_path: Path) -> None:
    with pytest.raises(ConfiguracaoInvalida):
        carregar_configuracao(_escrever(tmp_path, "[preferencias"))


def test_chave_desconhecida(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace("caixa_disponivel", "caixa_disponivle")

    with pytest.raises(ConfiguracaoInvalida, match="caixa_disponivle"):
        carregar_configuracao(_escrever(tmp_path, texto))


def test_preco_minimo_maior_que_maximo(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace("preco_minimo = 100000", "preco_minimo = 300000")

    with pytest.raises(ConfiguracaoInvalida, match="preco_minimo"):
        carregar_configuracao(_escrever(tmp_path, texto))


def test_percentual_fora_de_0_a_100(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace("percentual_financiado = 80", "percentual_financiado = 120")

    with pytest.raises(ConfiguracaoInvalida, match="percentual_financiado"):
        carregar_configuracao(_escrever(tmp_path, texto))


def test_caixa_negativo(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace("caixa_disponivel = 61000", "caixa_disponivel = -1")

    with pytest.raises(ConfiguracaoInvalida, match="caixa_disponivel"):
        carregar_configuracao(_escrever(tmp_path, texto))


def test_percentual_de_itbi_por_cidade_fora_de_0_a_100(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace('"Porto Alegre" = 3', '"Porto Alegre" = 101')

    with pytest.raises(ConfiguracaoInvalida, match="Porto Alegre"):
        carregar_configuracao(_escrever(tmp_path, texto))


def test_arquivo_que_nao_e_utf8(tmp_path: Path) -> None:
    caminho = tmp_path / "preferencias.toml"
    caminho.write_bytes(TOML_VALIDO.replace("Porto Alegre", "Taquarí").encode("latin-1"))

    with pytest.raises(ConfiguracaoInvalida, match="preferencias.toml") as erro:
        carregar_configuracao(caminho)

    assert "UTF-8" in str(erro.value)


def test_dinheiro_do_toml_com_tres_casas_e_recusado(tmp_path: Path) -> None:
    texto = TOML_VALIDO.replace("manutencao_mensal = 400", "manutencao_mensal = 400.000")
    assert texto != TOML_VALIDO
    with pytest.raises(ConfiguracaoInvalida, match="manutencao_mensal: .*2 casas decimais"):
        carregar_configuracao(_escrever(tmp_path, texto))
