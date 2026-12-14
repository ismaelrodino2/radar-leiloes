"""Leitura do arquivo de municípios do IBGE (gerado por scripts/baixar_municipios.py)."""

import json
from pathlib import Path

from radar.core.municipios import Municipio, Municipios

ARQUIVO_MUNICIPIOS = Path(__file__).resolve().parents[3] / "municipios_ibge.json"


class MunicipiosAusentes(Exception):
    def __init__(self, caminho: Path) -> None:
        super().__init__(
            f"Lista de municípios não encontrada em {caminho}: rode "
            "`uv run python scripts/baixar_municipios.py` (precisa da API do IBGE)."
        )


def carregar_municipios(caminho: Path = ARQUIVO_MUNICIPIOS) -> Municipios:
    try:
        texto = caminho.read_text(encoding="utf-8")
    except FileNotFoundError as erro:
        raise MunicipiosAusentes(caminho) from erro
    return Municipios(
        Municipio(item["codigo"], item["nome"], item["uf"]) for item in json.loads(texto)
    )
