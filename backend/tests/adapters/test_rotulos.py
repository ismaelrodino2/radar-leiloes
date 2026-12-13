from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from radar.adapters.rotulos import RotulosInvalidos, carregar_precos, carregar_rotulos
from radar.core.analise import TipoOnus
from radar.core.avaliacao_ia import ErroPreco, ResultadoDocumento, resumir
from tests.core.test_avaliacao_ia import _a


def test_carrega_rotulos(tmp_path: Path) -> None:
    (tmp_path / "r.json").write_text(
        '[{"arquivo": "matriculas/1.pdf", "onus": [{"tipo": "penhora", "cancelado": false},'
        ' {"tipo": "alienacao_fiduciaria", "cancelado": true}],'
        ' "fracao_ideal": false, "data_certidao": "2026-08-28"},'
        ' {"arquivo": "matriculas/2.pdf", "onus": [], "fracao_ideal": null,'
        ' "data_certidao": null}]',
        encoding="utf-8",
    )
    a, b = carregar_rotulos(tmp_path / "r.json")
    assert a.arquivo == "matriculas/1.pdf"
    assert a.onus == ((TipoOnus.ALIENACAO_FIDUCIARIA, True), (TipoOnus.PENHORA, False))
    assert a.fracao_ideal is False and a.data_certidao == date(2026, 8, 28)
    assert b.fracao_ideal is None and b.data_certidao is None


def test_rotulo_invalido_nomeia_o_item(tmp_path: Path) -> None:
    (tmp_path / "r.json").write_text(
        '[{"arquivo": "a.pdf", "onus": [{"tipo": "assombracao", "cancelado": false}]}]',
        encoding="utf-8",
    )
    with pytest.raises(RotulosInvalidos, match=r"item 1.*onus.*assombracao"):
        carregar_rotulos(tmp_path / "r.json")


def test_rotulo_data_invalida(tmp_path: Path) -> None:
    (tmp_path / "r.json").write_text(
        '[{"arquivo": "a.pdf", "onus": [], "data_certidao": "ontem"}]', encoding="utf-8"
    )
    with pytest.raises(RotulosInvalidos, match=r"item 1.*data_certidao"):
        carregar_rotulos(tmp_path / "r.json")


def test_rotulo_sem_arquivo(tmp_path: Path) -> None:
    (tmp_path / "r.json").write_text('[{"onus": []}]', encoding="utf-8")
    with pytest.raises(RotulosInvalidos, match=r"item 1.*arquivo"):
        carregar_rotulos(tmp_path / "r.json")


def test_rotulos_arquivo_ausente(tmp_path: Path) -> None:
    with pytest.raises(RotulosInvalidos, match="não encontrado"):
        carregar_rotulos(tmp_path / "nao_existe.json")


def test_carrega_precos(tmp_path: Path) -> None:
    (tmp_path / "p.toml").write_text(
        '["anthropic:claude-haiku-5-5"]\nentrada = 1.00\nsaida = 5.00\n', encoding="utf-8"
    )
    assert carregar_precos(tmp_path / "p.toml") == {
        "anthropic:claude-haiku-5-5": (Decimal("1.0"), Decimal("5.0"))
    }


def test_preco_invalido_nomeia_modelo_e_campo(tmp_path: Path) -> None:
    (tmp_path / "p.toml").write_text('["x:y"]\nentrada = 1.0\n', encoding="utf-8")
    with pytest.raises(ErroPreco, match=r"x:y.*saida"):
        carregar_precos(tmp_path / "p.toml")


def test_onus_repetidos_contam_cada_um(tmp_path: Path) -> None:
    # Duas penhoras iguais (atos diferentes) são dois ônus: o rótulo não pode juntá-las.
    (tmp_path / "r.json").write_text(
        '[{"arquivo": "a.pdf", "onus": [{"tipo": "penhora", "cancelado": false},'
        ' {"tipo": "penhora", "cancelado": false}], "fracao_ideal": null,'
        ' "data_certidao": null}]',
        encoding="utf-8",
    )
    [rotulo] = carregar_rotulos(tmp_path / "r.json")
    assert rotulo.onus == ((TipoOnus.PENHORA, False), (TipoOnus.PENHORA, False))
    previsto = _a([(TipoOnus.PENHORA, False), (TipoOnus.PENHORA, False)])
    m = resumir("m", [ResultadoDocumento(rotulo, previsto, None, 1.0, Decimal(0))])
    assert (m.precisao_onus, m.revocacao_onus) == (Decimal("1.00"), Decimal("1.00"))
