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

from radar.adapters.mapas.download import arquivo_osm, arquivo_setores
from radar.adapters.mapas.download import setores_ipea as setores_ipea_de
from radar.adapters.ocr import OcrFalhou, dividir_comando

COMANDO_GDAL_PADRAO = (
    'docker run --rm -v "{pasta}:/mapas" -w /mapas ghcr.io/osgeo/gdal:ubuntu-small-3.13.4 ogr2ogr'
)
OSMCONF = Path(__file__).with_name("osmconf_radar.ini")
TIMEOUT_S = 3 * 60 * 60

# Retângulo em volta de cada estado (lon mín., lat mín., lon máx., lat máx.), com folga. Pega um
# pouco dos vizinhos, o que não atrapalha: a carga só guarda o que cai nos setores do estado.
# Ilhas oceânicas distantes (Trindade, Noronha) ficam de fora.
RECORTES: dict[str, tuple[float, float, float, float]] = {
    "AC": (-74.1, -11.3, -66.5, -7.0),
    "AL": (-38.4, -10.7, -35.0, -8.7),
    "AM": (-74.0, -10.0, -56.0, 2.4),
    "AP": (-55.0, -1.4, -49.7, 4.6),
    "BA": (-46.8, -18.5, -37.2, -8.4),
    "CE": (-41.6, -8.0, -37.1, -2.6),
    "DF": (-48.4, -16.2, -47.2, -15.4),
    "ES": (-41.9, -21.4, -39.5, -17.8),
    "GO": (-53.4, -19.6, -45.8, -12.3),
    "MA": (-48.9, -10.4, -41.7, -0.9),
    "MG": (-51.2, -23.0, -39.8, -14.1),
    "MS": (-58.3, -24.2, -50.8, -17.0),
    "MT": (-61.8, -18.2, -50.1, -7.2),
    "PA": (-59.0, -10.0, -45.9, 2.7),
    "PB": (-38.9, -8.4, -34.7, -5.9),
    "PE": (-41.5, -9.6, -34.7, -7.1),
    "PI": (-46.0, -11.0, -40.2, -2.6),
    "PR": (-54.7, -26.8, -48.0, -22.4),
    "RJ": (-45.0, -23.5, -40.8, -20.6),
    "RN": (-38.7, -7.1, -34.8, -4.7),
    "RO": (-67.0, -13.8, -59.6, -7.8),
    "RR": (-65.0, -1.7, -58.7, 5.4),
    "RS": (-57.7, -33.8, -49.6, -27.0),
    "SC": (-54.0, -29.5, -48.2, -25.8),
    "SE": (-38.4, -11.7, -36.3, -9.4),
    "SP": (-53.2, -25.4, -44.0, -19.7),
    "TO": (-50.9, -13.6, -45.6, -5.0),
}
_COMERCIO = (
    "shop IS NOT NULL OR amenity IN ('restaurant','cafe','bar','fast_food','pharmacy','bank') "
    "OR leisure = 'fitness_centre'"
)


class ConversaoFalhou(Exception):
    """O ogr2ogr não rodou ou falhou; a mensagem já é para o usuário."""


@dataclass(frozen=True)
class Conversao:
    nome: str
    entrada: str
    saida: str
    argumentos: tuple[str, ...]


def _recorte(uf: str) -> tuple[str, ...]:
    return ("-spat", *(str(v) for v in RECORTES[uf]))


# Nomes de campos e camadas conferidos nos arquivos reais (plano 11, Task 11).
def conversoes_para(uf: str) -> tuple[Conversao, ...]:
    """O que o estado converte; as saídas ficam em `convertidos/<UF>/`."""
    uf = uf.upper()
    pasta = f"convertidos/{uf}"
    setores, setores_ipea = arquivo_setores(uf), setores_ipea_de(uf)
    osm = (*("--config", "OSM_CONFIG_FILE", OSMCONF.name), *_recorte(uf))
    conversoes = [
        Conversao(
            "setores",
            setores,
            f"{pasta}/setores.csv",
            (
                "-dialect",
                "OGRSQL",
                "-sql",
                "SELECT CD_SETOR AS codigo, CD_MUN AS municipio, SITUACAO AS situacao "
                f"FROM {setores.removesuffix('.gpkg')}",
            ),
        ),
        # Cópia do IPEA (geobr): códigos como número real, que a carga devolve a texto.
        Conversao(
            "setores_ipea",
            setores_ipea,
            f"{pasta}/setores_ipea.csv",
            (
                "-dialect",
                "OGRSQL",
                "-sql",
                "SELECT code_tract AS codigo, code_muni AS municipio, situacao "
                f'FROM "{setores_ipea.removesuffix(".gpkg")}"',
            ),
        ),
        Conversao("favelas", "poligonos_FCUs_shp.zip", f"{pasta}/favelas.csv", _recorte(uf)),
        Conversao(
            "favelas_nao_setorizadas",
            "FCUs_nao_setorizadas_shp_20260410.zip",
            f"{pasta}/favelas_nao_setorizadas.csv",
            _recorte(uf),
        ),
        Conversao(
            "comercio_pontos",
            arquivo_osm(uf),
            f"{pasta}/comercio_pontos.csv",
            (*osm, "points", "-where", _COMERCIO, "-select", "shop,amenity,leisure"),
        ),
        Conversao(
            "comercio_areas",
            arquivo_osm(uf),
            f"{pasta}/comercio_areas.csv",
            (*osm, "multipolygons", "-where", _COMERCIO, "-select", "shop,amenity,leisure"),
        ),
    ]
    if uf == "RS":
        conversoes += [
            Conversao(
                "enchente",
                "cheias_rhguaiba_2024_db_v14.gpkg",
                f"{pasta}/enchente.csv",
                ("analise_ada_inundacao_20240506",),
            ),
            Conversao(
                "enchente_cobertura",
                "cheias_rhguaiba_2024_db_v14.gpkg",
                f"{pasta}/enchente_cobertura.csv",
                ("rhguaiba_bacia",),
            ),
        ]
    return tuple(conversoes)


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
    conversoes: Sequence[Conversao],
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
