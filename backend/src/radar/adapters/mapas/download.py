"""Download dos mapas públicos para `dados/mapas/` (nada da Caixa).

Um arquivo por vez, com o User-Agent do projeto e pausa entre downloads. O arquivo é gravado em
`.tmp` e só troca o antigo no fim: uma conexão que cai no meio não estraga o que já havia.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

import httpx

from radar.adapters.download_caixa import USER_AGENT

_IBGE_FTP = "https://ftp.ibge.gov.br"
_RENDA = (
    f"{_IBGE_FTP}/Censos/Censo_Demografico_2022/"
    "Agregados_por_Setores_Censitarios_Rendimento_do_Responsavel"
)
_FAVELAS = (
    f"{_IBGE_FTP}/Censos/Censo_Demografico_2022/"
    "Favelas_e_comunidades_urbanas_Resultados_do_universo/arquivos_vetoriais"
)
_AGREGADOS = "https://servicodados.ibge.gov.br/api/v3/agregados"


@dataclass(frozen=True)
class FonteMapa:
    nome: str
    url: str
    arquivo: str
    # `None`: baixa uma vez (retrato fixo, como o Censo); senão, renova depois de tantos dias.
    renovar_dias: int | None


FONTES: tuple[FonteMapa, ...] = (
    FonteMapa(
        "cnefe",
        f"{_IBGE_FTP}/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/"
        "Censo_Demografico_2022/Arquivos_CNEFE/CSV/UF/43_RS.zip",
        "43_RS.zip",
        None,
    ),
    FonteMapa(
        "renda_setores",
        f"{_RENDA}/Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip",
        "Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip",
        None,
    ),
    FonteMapa(
        "renda_municipios",
        f"{_RENDA}/Agregados_por_municipios_renda_responsavel_BR_20260508_csv.zip",
        "Agregados_por_municipios_renda_responsavel_BR_20260508_csv.zip",
        None,
    ),
    FonteMapa(
        "dicionario_renda",
        f"{_RENDA}/dicionario_de_dados_renda_responsavel_20260508.xlsx",
        "dicionario_de_dados_renda_responsavel_20260508.xlsx",
        None,
    ),
    FonteMapa(
        "setores",
        "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/"
        "malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/setores/gpkg/UF/RS/"
        "RS_setores_CD2022.gpkg",
        "RS_setores_CD2022.gpkg",
        None,
    ),
    FonteMapa("favelas", f"{_FAVELAS}/poligonos_FCUs_shp.zip", "poligonos_FCUs_shp.zip", None),
    FonteMapa(
        "favelas_nao_setorizadas",
        f"{_FAVELAS}/FCUs_nao_setorizadas_shp_20260410.zip",
        "FCUs_nao_setorizadas_shp_20260410.zip",
        None,
    ),
    FonteMapa(
        "enchente",
        "https://zenodo.org/records/14617475/files/cheias_rhguaiba_2024_db_v14.gpkg?download=1",
        "cheias_rhguaiba_2024_db_v14.gpkg",
        None,
    ),
    FonteMapa(
        "osm",
        "https://download.geofabrik.de/south-america/brazil/sul/sul-latest.osm.pbf",
        "sul-latest.osm.pbf",
        30,
    ),
    FonteMapa(
        "crescimento",
        f"{_AGREGADOS}/4709/periodos/2022/variaveis/10605?localidades=N3[43]|N6[N3[43]]",
        "ibge_4709_crescimento.json",
        None,
    ),
    FonteMapa(
        "ocasional",
        f"{_AGREGADOS}/4711/periodos/2022/variaveis/1000617"
        "?localidades=N6[N3[43]]&classificacao=3[60003]",
        "ibge_4711_uso_ocasional.json",
        None,
    ),
)


class StatusDownloadMapa(StrEnum):
    BAIXADO = "baixado"
    JA_TINHA = "já tinha"
    ERRO = "erro"


def criar_cliente_mapas(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    # Os arquivos são grandes (até ~400 MB) e alguns servidores redirecionam para o arquivo.
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(60.0, read=300.0),
        follow_redirects=True,
        transport=transport,
    )


def _em_dia(destino: Path, fonte: FonteMapa, agora: datetime) -> bool:
    if not destino.exists():
        return False
    if fonte.renovar_dias is None:
        return True
    modificado = datetime.fromtimestamp(destino.stat().st_mtime, UTC)
    return agora - modificado < timedelta(days=fonte.renovar_dias)


def _baixar(cliente: httpx.Client, fonte: FonteMapa, destino: Path) -> str | None:
    """Baixa para `.tmp` e troca no fim; devolve a mensagem de erro, ou `None`."""
    temporario = destino.with_name(destino.name + ".tmp")
    try:
        with cliente.stream("GET", fonte.url) as resposta:
            if resposta.status_code != 200:
                return f"o servidor respondeu {resposta.status_code}"
            destino.parent.mkdir(parents=True, exist_ok=True)
            with temporario.open("wb") as arquivo:
                for pedaco in resposta.iter_bytes():
                    arquivo.write(pedaco)
        temporario.replace(destino)
        return None
    except (httpx.HTTPError, OSError) as erro:
        return str(erro) or erro.__class__.__name__
    finally:
        temporario.unlink(missing_ok=True)


def baixar_fontes(
    cliente: httpx.Client,
    pasta: Path,
    agora: datetime,
    fontes: Sequence[FonteMapa] = FONTES,
    pausa_s: float = 5,
    dormir: Callable[[float], None] = time.sleep,
) -> list[tuple[FonteMapa, StatusDownloadMapa, str | None]]:
    resultado: list[tuple[FonteMapa, StatusDownloadMapa, str | None]] = []
    tentou = False
    for fonte in fontes:
        destino = pasta / fonte.arquivo
        if _em_dia(destino, fonte, agora):
            resultado.append((fonte, StatusDownloadMapa.JA_TINHA, None))
            continue
        if tentou:
            dormir(pausa_s)
        tentou = True
        erro = _baixar(cliente, fonte, destino)
        status = StatusDownloadMapa.ERRO if erro else StatusDownloadMapa.BAIXADO
        resultado.append((fonte, status, erro))
    return resultado
