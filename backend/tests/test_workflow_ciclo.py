"""As travas da rodada na nuvem, que roda num repositório público com segredos."""

from pathlib import Path
from typing import Any

import yaml

ARQUIVO = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ciclo.yml"


def _ler() -> dict[Any, Any]:
    conteudo = yaml.safe_load(ARQUIVO.read_text(encoding="utf-8"))
    assert isinstance(conteudo, dict)
    return conteudo


def test_so_roda_na_main_ligada_e_nunca_por_pull_request() -> None:
    fluxo = _ler()
    assert set(fluxo[True]) == {"schedule", "workflow_dispatch"}  # `on` vira True no YAML 1.1
    trabalho = fluxo["jobs"]["ciclo"]
    assert "refs/heads/main" in trabalho["if"] and "RADAR_NUVEM_LIGADA == 'true'" in trabalho["if"]
    assert trabalho["environment"] == "nuvem"
    assert fluxo["permissions"] == {"contents": "read"}


def test_registro_publico_e_fonte_do_github() -> None:
    passos = _ler()["jobs"]["ciclo"]["steps"]
    [rodada] = [p for p in passos if "radar ciclo" in p.get("run", "")]
    assert rodada["env"]["RADAR_REGISTRO_PUBLICO"] == "true"
    assert rodada["env"]["RADAR_FONTE_LISTA"] == "github"


def test_acoes_de_terceiros_fixadas_pelo_commit() -> None:
    usadas = [p["uses"] for p in _ler()["jobs"]["ciclo"]["steps"] if "uses" in p]
    assert usadas and all(len(u.split("@")[1]) == 40 for u in usadas)
