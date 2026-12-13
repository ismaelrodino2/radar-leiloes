import re
from pathlib import Path

import pytest

from radar.adapters.mapas.referencias import Referencia, ReferenciasInvalidas, ler_referencias
from radar.core.localizacao import Opiniao, Ponto

EXEMPLO = Path(__file__).resolve().parents[3] / "referencias.exemplo.toml"


def escrever(tmp_path: Path, conteudo: str) -> Path:
    caminho = tmp_path / "referencias.toml"
    caminho.write_text(conteudo, encoding="utf-8")
    return caminho


def test_le_o_arquivo_de_exemplo() -> None:
    lugares = ler_referencias(EXEMPLO)
    assert lugares[0] == Referencia(
        "Prefeitura de Porto Alegre",
        "PORTO ALEGRE",
        "CENTRO HISTORICO",
        "PRACA MONTEVIDEO, N. 10",
        Opiniao.BOM,
        None,
    )


def test_ponto_dado(tmp_path: Path) -> None:
    caminho = escrever(
        tmp_path,
        '[[lugar]]\nnome = "Praça"\ncidade = "CIDADE"\nbairro = "B"\nendereco = ""\n'
        'opiniao = "ruim"\nlat = -30.5\nlon = -51.5\n',
    )
    assert ler_referencias(caminho)[0].ponto == Ponto(-51.5, -30.5)


@pytest.mark.parametrize(
    ("conteudo", "mensagem"),
    [
        ("isto não é toml = = =", "TOML inválido"),
        ("", "nenhum [[lugar]]"),
        (
            '[[lugar]]\nnome = "X"\ncidade = "C"\nbairro = "B"\nendereco = "R"\n'
            'opiniao = "otimo"\n',
            "opiniao de X precisa ser bom, medio ou ruim",
        ),
        (
            '[[lugar]]\nnome = "X"\ncidade = "C"\nbairro = "B"\nendereco = "R"\n'
            'opiniao = "bom"\nlat = -30.0\n',
            "X: lat e lon vão juntos",
        ),
        ('[[lugar]]\nnome = "X"\nopiniao = "bom"\n', "X: falta cidade"),
    ],
)
def test_erros(tmp_path: Path, conteudo: str, mensagem: str) -> None:
    with pytest.raises(ReferenciasInvalidas, match=re.escape(mensagem)):
        ler_referencias(escrever(tmp_path, conteudo))


def test_arquivo_ausente(tmp_path: Path) -> None:
    with pytest.raises(ReferenciasInvalidas, match="não achei"):
        ler_referencias(tmp_path / "nao_existe.toml")
