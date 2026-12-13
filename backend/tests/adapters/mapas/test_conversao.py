import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from radar.adapters.mapas.conversao import (
    COMANDO_GDAL_PADRAO,
    CONVERSOES,
    Conversao,
    ConversaoFalhou,
    converter,
)

SETORES = Conversao(
    "setores",
    "RS_setores_CD2022.gpkg",
    "convertidos/setores.csv",
    ("-sql", "SELECT CD_SETOR AS codigo FROM RS_setores_CD2022"),
)


class Executar:
    def __init__(self, codigo: int = 0, stderr: str = "", erro: Exception | None = None) -> None:
        self.chamadas: list[tuple[list[str], dict[str, Any]]] = []
        self.codigo, self.stderr, self.erro = codigo, stderr, erro

    def __call__(self, argumentos: list[str], **opcoes: Any) -> subprocess.CompletedProcess[str]:
        self.chamadas.append((argumentos, opcoes))
        if self.erro:
            raise self.erro
        saida = Path(opcoes["cwd"]) / argumentos[argumentos.index("CSV") + 1]
        saida.write_text("WKT\n", encoding="utf-8")
        return subprocess.CompletedProcess(argumentos, self.codigo, "", self.stderr)


def test_monta_o_comando_do_container(tmp_path: Path) -> None:
    (tmp_path / "RS_setores_CD2022.gpkg").write_bytes(b"gpkg")
    executar = Executar()
    saidas = converter(tmp_path, COMANDO_GDAL_PADRAO, [SETORES], executar)
    assert saidas == [tmp_path / "convertidos" / "setores.csv"]
    argumentos, opcoes = executar.chamadas[0]
    assert argumentos[:3] == ["docker", "run", "--rm"]
    assert f"{tmp_path.resolve().as_posix()}:/mapas" in argumentos
    assert "ogr2ogr" in argumentos
    fim = argumentos[argumentos.index("ogr2ogr") + 1 :]
    assert fim[:3] == ["-f", "CSV", "convertidos/setores.csv"]
    assert "RS_setores_CD2022.gpkg" in fim
    assert fim[-2:] == ["-sql", "SELECT CD_SETOR AS codigo FROM RS_setores_CD2022"]
    assert {"GEOMETRY=AS_WKT", "EPSG:4326"} <= set(fim)
    # A bacia da enchente vem em 3D; a carga espera geometria 2D.
    assert fim[fim.index("-dim") + 1] == "XY"
    assert opcoes["cwd"] == tmp_path
    assert (tmp_path / "osmconf_radar.ini").exists()


def test_pula_a_conversao_em_dia(tmp_path: Path) -> None:
    entrada = tmp_path / "RS_setores_CD2022.gpkg"
    entrada.write_bytes(b"gpkg")
    os.utime(entrada, (1, 1))
    (tmp_path / "convertidos").mkdir()
    (tmp_path / "convertidos" / "setores.csv").write_text("WKT\n", encoding="utf-8")
    executar = Executar()
    converter(tmp_path, COMANDO_GDAL_PADRAO, [SETORES], executar)
    assert executar.chamadas == []


def test_erro_do_ogr2ogr(tmp_path: Path) -> None:
    (tmp_path / "RS_setores_CD2022.gpkg").write_bytes(b"gpkg")
    executar = Executar(codigo=1, stderr="ERROR 1: camada não existe")
    with pytest.raises(ConversaoFalhou, match="camada não existe"):
        converter(tmp_path, COMANDO_GDAL_PADRAO, [SETORES], executar)
    assert not (tmp_path / "convertidos" / "setores.csv").exists()


def test_sem_docker(tmp_path: Path) -> None:
    (tmp_path / "RS_setores_CD2022.gpkg").write_bytes(b"gpkg")
    with pytest.raises(ConversaoFalhou, match="docker"):
        converter(tmp_path, COMANDO_GDAL_PADRAO, [SETORES], Executar(erro=FileNotFoundError()))


def test_entrada_ausente(tmp_path: Path) -> None:
    with pytest.raises(ConversaoFalhou, match="radar mapas baixar"):
        converter(tmp_path, COMANDO_GDAL_PADRAO, [SETORES], Executar())


def test_conversoes_tem_saidas_unicas() -> None:
    assert len({c.saida for c in CONVERSOES}) == len(CONVERSOES)
    assert all(c.saida.startswith("convertidos/") for c in CONVERSOES)
