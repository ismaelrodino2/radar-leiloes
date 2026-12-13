from decimal import Decimal

import pytest

from radar.core.descricao import Descricao, ler_descricao


def test_le_apartamento_completo() -> None:
    d = ler_descricao(
        "Apartamento, 50.00 de área total, 45.00 de área privativa, "
        "0.00 de área do terreno, 2 qto(s), 1 vaga(s) de garagem."
    )
    assert d == Descricao("Apartamento", Decimal("50.00"), Decimal("45.00"), 2, 1, False)


def test_area_zero_e_ausencias_viram_none() -> None:
    d = ler_descricao(
        "Casa, 0.00 de área total, 0.00 de área privativa, 120.00 de área do terreno."
    )
    assert (d.area_total, d.area_privativa, d.quartos, d.vagas) == (None, None, None, None)


def test_vaga_zero_literal_continua_zero() -> None:
    assert ler_descricao("Apartamento, 0 vaga(s) de garagem.").vagas == 0


def test_texto_vazio() -> None:
    assert ler_descricao("") == Descricao(None, None, None, None, None, False)


def test_tipo_sem_virgula() -> None:
    assert ler_descricao("  Terreno ").tipo == "Terreno"


@pytest.mark.parametrize(
    "trecho", ["Fração ideal de 50%", "NUA PROPRIEDADE", "venda de direitos aquisitivos"]
)
def test_menciona_fracao(trecho: str) -> None:
    assert ler_descricao(f"Apartamento, {trecho}.").menciona_fracao


def test_cessao_de_direitos_e_sem_mencao() -> None:
    assert ler_descricao("Apartamento, cessão de direitos.").menciona_fracao
    assert not ler_descricao("Apartamento, 2 qto(s).").menciona_fracao
