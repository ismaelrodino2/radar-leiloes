from dataclasses import replace
from decimal import Decimal

import pytest

from radar.core.regras import (
    FOLGA_POR_PERFIL,
    REGRAS_POR_PERFIL,
    Perfil,
    Regra,
    aplicar_perfil,
)


def test_tabela_dos_perfis() -> None:
    assert REGRAS_POR_PERFIL[Perfil.CONSERVADOR] == frozenset(Regra)
    assert REGRAS_POR_PERFIL[Perfil.EQUILIBRADO] == {
        Regra.GRAVAME,
        Regra.FRACAO_IDEAL,
        Regra.MATRICULA_INDISPONIVEL,
        Regra.OCUPADO,
    }
    assert REGRAS_POR_PERFIL[Perfil.AGRESSIVO] == frozenset()
    assert FOLGA_POR_PERFIL == {
        Perfil.CONSERVADOR: 0,
        Perfil.EQUILIBRADO: 0,
        Perfil.AGRESSIVO: 10,
    }
    assert all(isinstance(v, Decimal) for v in FOLGA_POR_PERFIL.values())


def test_tabelas_sao_somente_leitura() -> None:
    with pytest.raises(TypeError):
        REGRAS_POR_PERFIL[Perfil.AGRESSIVO] = frozenset()  # type: ignore[index]
    with pytest.raises(TypeError):
        FOLGA_POR_PERFIL[Perfil.AGRESSIVO] = Decimal(1)  # type: ignore[index]


def test_aplicar_perfil_copia_regras_folga_e_area() -> None:
    cfg = aplicar_perfil(Perfil.AGRESSIVO)
    assert cfg.ligadas == frozenset()
    assert cfg.folga_caixa_percentual == Decimal(10)
    assert cfg.area_minima_m2 == Decimal(30)
    assert aplicar_perfil(Perfil.CONSERVADOR, Decimal(40)).area_minima_m2 == 40


def test_mexer_num_switch_marca_alterado() -> None:
    cfg = aplicar_perfil(Perfil.EQUILIBRADO)
    assert not cfg.alterado
    assert replace(cfg, ligadas=cfg.ligadas - {Regra.GRAVAME}).alterado


def test_mexer_na_folga_marca_alterado_mas_area_minima_nao() -> None:
    cfg = aplicar_perfil(Perfil.EQUILIBRADO)
    assert replace(cfg, folga_caixa_percentual=Decimal(5)).alterado
    assert not replace(cfg, area_minima_m2=Decimal(50)).alterado
