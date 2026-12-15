from pathlib import Path

import pytest

from radar.adapters.municipios import MunicipiosAusentes, carregar_municipios
from tests.municipios_exemplo import MUNICIPIOS_EXEMPLO, MUNICIPIOS_EXEMPLO_JSON


def test_carregar_municipios(tmp_path: Path) -> None:
    arquivo = tmp_path / "municipios.json"
    arquivo.write_text(MUNICIPIOS_EXEMPLO_JSON, encoding="utf-8")
    lidos = carregar_municipios(arquivo)
    for uf in ("RS", "SP", "MG"):
        assert lidos.do_estado(uf) == MUNICIPIOS_EXEMPLO.do_estado(uf)


def test_arquivo_ausente(tmp_path: Path) -> None:
    with pytest.raises(MunicipiosAusentes, match="baixar_municipios.py"):
        carregar_municipios(tmp_path / "nao_existe.json")
