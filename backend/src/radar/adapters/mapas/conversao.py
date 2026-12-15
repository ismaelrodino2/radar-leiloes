"""Conversão dos mapas (gpkg, shp, pbf) para CSV com WKT, pelo `ogr2ogr` do GDAL num container.

O GDAL nunca roda no Windows (as DLLs dele seriam bloqueadas aqui): o comando padrão é o do
container, e o processo roda com a pasta dos mapas como diretório atual, então os caminhos dos
argumentos são relativos e valem também para um `ogr2ogr` instalado.
"""

import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from radar.adapters.ocr import OcrFalhou, dividir_comando

COMANDO_GDAL_PADRAO = (
    'docker run --rm -v "{pasta}:/mapas" -w /mapas ghcr.io/osgeo/gdal:ubuntu-small-3.13.4 ogr2ogr'
)
# Retângulo em volta do RS (lon mín., lat mín., lon máx., lat máx.). Pega um pouco de SC e do
# Uruguai, o que não atrapalha: comércio do outro lado da divisa também está a pé.
RECORTE_RS = (-57.7, -33.8, -49.6, -27.0)
OSMCONF = Path(__file__).with_name("osmconf_radar.ini")
TIMEOUT_S = 3 * 60 * 60

_RECORTE = ("-spat", *(str(v) for v in RECORTE_RS))
_COMERCIO = (
    "shop IS NOT NULL OR amenity IN ('restaurant','cafe','bar','fast_food','pharmacy','bank') "
    "OR leisure = 'fitness_centre'"
)
_OSM = ("--config", "OSM_CONFIG_FILE", OSMCONF.name, *_RECORTE)


class ConversaoFalhou(Exception):
    """O ogr2ogr não rodou ou falhou; a mensagem já é para o usuário."""


@dataclass(frozen=True)
class Conversao:
    nome: str
    entrada: str
    saida: str
    argumentos: tuple[str, ...]


# Nomes de campos e camadas conferidos nos arquivos reais (plano 11, Task 11).
CONVERSOES: tuple[Conversao, ...] = (
    Conversao(
        "setores",
        "RS_setores_CD2022.gpkg",
        "convertidos/setores.csv",
        (
            "-dialect",
            "OGRSQL",
            "-sql",
            "SELECT CD_SETOR AS codigo, CD_MUN AS municipio, SITUACAO AS situacao "
            "FROM RS_setores_CD2022",
        ),
    ),
    # Cópia do IPEA (geobr): códigos como número real, que a carga devolve a texto.
    Conversao(
        "setores_ipea",
        "43census_tract_2022.gpkg",
        "convertidos/setores_ipea.csv",
        (
            "-dialect",
            "OGRSQL",
            "-sql",
            "SELECT code_tract AS codigo, code_muni AS municipio, situacao "
            'FROM "43census_tract_2022"',
        ),
    ),
    Conversao("favelas", "poligonos_FCUs_shp.zip", "convertidos/favelas.csv", _RECORTE),
    Conversao(
        "favelas_nao_setorizadas",
        "FCUs_nao_setorizadas_shp_20260410.zip",
        "convertidos/favelas_nao_setorizadas.csv",
        _RECORTE,
    ),
    Conversao(
        "enchente",
        "cheias_rhguaiba_2024_db_v14.gpkg",
        "convertidos/enchente.csv",
        ("analise_ada_inundacao_20240506",),
    ),
    Conversao(
        "enchente_cobertura",
        "cheias_rhguaiba_2024_db_v14.gpkg",
        "convertidos/enchente_cobertura.csv",
        ("rhguaiba_bacia",),
    ),
    Conversao(
        "comercio_pontos",
        "sul-latest.osm.pbf",
        "convertidos/comercio_pontos.csv",
        (*_OSM, "points", "-where", _COMERCIO, "-select", "shop,amenity,leisure"),
    ),
    Conversao(
        "comercio_areas",
        "sul-latest.osm.pbf",
        "convertidos/comercio_areas.csv",
        (*_OSM, "multipolygons", "-where", _COMERCIO, "-select", "shop,amenity,leisure"),
    ),
)


def _origem(entrada: str) -> str:
    # O GDAL lê o shapefile de dentro do zip, sem descompactar.
    return f"/vsizip/{entrada}" if entrada.endswith(".zip") else entrada


def _argumentos(comando: str, pasta: Path, conversao: Conversao) -> list[str]:
    try:
        base = dividir_comando(comando)
    except OcrFalhou as erro:
        raise ConversaoFalhou("RADAR_GDAL_COMANDO está vazio.") from erro
    base = [parte.replace("{pasta}", pasta.resolve().as_posix()) for parte in base]
    return [
        *base,
        "-f",
        "CSV",
        conversao.saida,
        _origem(conversao.entrada),
        "-lco",
        "GEOMETRY=AS_WKT",
        "-t_srs",
        "EPSG:4326",
        "-dim",
        "XY",
        *conversao.argumentos,
    ]


def converter(
    pasta: Path,
    comando: str,
    conversoes: Sequence[Conversao] = CONVERSOES,
    executar: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> list[Path]:
    """Converte o que falta ou mudou; devolve os CSV, na ordem das conversões."""
    if pasta.exists():
        shutil.copyfile(OSMCONF, pasta / OSMCONF.name)
    saidas: list[Path] = []
    for conversao in conversoes:
        entrada, saida = pasta / conversao.entrada, pasta / conversao.saida
        if not entrada.exists():
            raise ConversaoFalhou(f"falta {entrada}: rode `radar mapas baixar`.")
        saidas.append(saida)
        if saida.exists() and saida.stat().st_mtime >= entrada.stat().st_mtime:
            continue
        saida.parent.mkdir(parents=True, exist_ok=True)
        saida.unlink(missing_ok=True)
        try:
            resultado = executar(
                _argumentos(comando, pasta, conversao),
                cwd=pasta,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_S,
            )
        except FileNotFoundError as erro:
            raise ConversaoFalhou(
                "não achei o docker para rodar o GDAL. O Docker Desktop está instalado e aberto?"
            ) from erro
        except subprocess.TimeoutExpired as erro:
            saida.unlink(missing_ok=True)
            raise ConversaoFalhou(f"{conversao.nome}: o ogr2ogr passou do tempo") from erro
        if resultado.returncode != 0:
            saida.unlink(missing_ok=True)
            fim = (resultado.stderr or "").strip()[-500:]
            raise ConversaoFalhou(f"{conversao.nome}: o ogr2ogr falhou: {fim}")
    return saidas
