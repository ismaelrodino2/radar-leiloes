"""Baixa a lista de municípios da API do IBGE e grava backend/municipios_ibge.json.

Uso (em backend/): uv run python scripts/baixar_municipios.py
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx

from radar.adapters.download_caixa import USER_AGENT
from radar.adapters.municipios import ARQUIVO_MUNICIPIOS

URL = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios"
MINIMO_ESPERADO = 5500


def _sigla(item: dict[str, Any]) -> str:
    micro = item.get("microrregiao")
    if micro is not None:
        return str(micro["mesorregiao"]["UF"]["sigla"])
    return str(item["regiao-imediata"]["regiao-intermediaria"]["UF"]["sigla"])


def main() -> int:
    resposta = httpx.get(URL, headers={"User-Agent": USER_AGENT}, timeout=60)
    resposta.raise_for_status()
    municipios = sorted(
        (
            {"codigo": str(item["id"]), "nome": item["nome"], "uf": _sigla(item)}
            for item in resposta.json()
        ),
        key=lambda m: (m["uf"], m["nome"]),
    )
    if len(municipios) < MINIMO_ESPERADO:
        print(f"Vieram só {len(municipios)} municípios; nada foi gravado.", file=sys.stderr)
        return 1
    destino: Path = ARQUIVO_MUNICIPIOS
    temporario = destino.with_suffix(".json.tmp")
    temporario.write_text(
        json.dumps(municipios, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporario, destino)
    print(f"{len(municipios)} municípios gravados em {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
