"""Download dos mapas públicos para `dados/mapas/` (nada da Caixa).

Um arquivo por vez, com o User-Agent do projeto e pausa entre downloads. O arquivo é gravado em
`.tmp` e só troca o antigo no fim: uma conexão que cai no meio não estraga o que já havia.

Cada estado da configuração baixa os seus arquivos (`fontes_para`); os do país inteiro e o OSM de
cada região são baixados uma vez só.

Quando o IBGE não responde, as fontes dele que têm cópia no GitHub do IPEA baixam a cópia
(spec `2026-12-14-ipea-reserva-design.md`). O original é tentado de novo a cada rodada, enquanto
faltar, e a cópia é apagada quando todos os originais que ela substitui estão na pasta.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

import httpx

from radar.adapters.download_caixa import USER_AGENT
from radar.core.municipios import UFS

_IBGE_FTP = "https://ftp.ibge.gov.br"
_RENDA = (
    f"{_IBGE_FTP}/Censos/Censo_Demografico_2022/"
    "Agregados_por_Setores_Censitarios_Rendimento_do_Responsavel"
)
_FAVELAS = (
    f"{_IBGE_FTP}/Censos/Censo_Demografico_2022/"
    "Favelas_e_comunidades_urbanas_Resultados_do_universo/arquivos_vetoriais"
)
_SETORES = (
    "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/"
    "malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/setores/gpkg/UF"
)
_AGREGADOS = "https://servicodados.ibge.gov.br/api/v3/agregados"
_GITHUB = "https://github.com"
_GEOFABRIK = "https://download.geofabrik.de/south-america/brazil"

# Cópias do Censo 2022 publicadas pelo IPEA (geobr e censobr).
RENDA_IPEA = "2022_tracts_responsavelrenda_v1.0.0.parquet"
FAVELAS_IPEA = "favelas_2022.parquet"

# O extrato do OpenStreetMap que o Geofabrik publica por região (um arquivo serve vários estados).
REGIAO_OSM = {
    **dict.fromkeys(("RS", "SC", "PR"), "sul"),
    **dict.fromkeys(("SP", "MG", "RJ", "ES"), "sudeste"),
    **dict.fromkeys(("DF", "GO", "MS", "MT"), "centro-oeste"),
    **dict.fromkeys(("AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"), "nordeste"),
    **dict.fromkeys(("AC", "AM", "AP", "PA", "RO", "RR", "TO"), "norte"),
}
assert set(REGIAO_OSM) == set(UFS)


def setores_ipea(uf: str) -> str:
    """A malha de setores do estado na cópia do IPEA (geobr): `43census_tract_2022.gpkg`."""
    return f"{UFS[uf]}census_tract_2022.gpkg"


def arquivo_setores(uf: str) -> str:
    return f"{uf}_setores_CD2022.gpkg"


def arquivo_crescimento(uf: str) -> str:
    return f"ibge_4709_crescimento_{uf}.json"


def arquivo_ocasional(uf: str) -> str:
    return f"ibge_4711_uso_ocasional_{uf}.json"


def arquivo_osm(uf: str) -> str:
    return f"{REGIAO_OSM[uf]}-latest.osm.pbf"


@dataclass(frozen=True)
class CopiaMapa:
    url: str
    arquivo: str


@dataclass(frozen=True)
class FonteMapa:
    nome: str
    url: str
    arquivo: str
    # `None`: baixa uma vez (retrato fixo, como o Censo); senão, renova depois de tantos dias.
    renovar_dias: int | None
    # A cópia que entra quando o original não vem.
    reserva: CopiaMapa | None = None
    # Sem cópia: o que acontece quando o original não vem (a falta não faz o comando falhar).
    sem_copia: str | None = None
    # O estado da fonte; `None` para a fonte do país inteiro ou de uma região.
    uf: str | None = None


_COPIA_FAVELAS = CopiaMapa(
    f"{_GITHUB}/ipea/geobr_prep_data/releases/download/v2.0.0/{FAVELAS_IPEA}", FAVELAS_IPEA
)

# Do país inteiro: cada estado filtra o seu na carga.
NACIONAIS: tuple[FonteMapa, ...] = (
    FonteMapa(
        "renda_setores",
        f"{_RENDA}/Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip",
        "Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip",
        None,
        CopiaMapa(
            f"{_GITHUB}/ipea/censobr_prep_data/releases/download/v1.0.0/{RENDA_IPEA}", RENDA_IPEA
        ),
    ),
    FonteMapa(
        "renda_municipios",
        f"{_RENDA}/Agregados_por_municipios_renda_responsavel_BR_20260508_csv.zip",
        "Agregados_por_municipios_renda_responsavel_BR_20260508_csv.zip",
        None,
        sem_copia="a carga calcula a renda da cidade pelos setores (aproximação)",
    ),
    FonteMapa(
        "dicionario_renda",
        f"{_RENDA}/dicionario_de_dados_renda_responsavel_20260508.xlsx",
        "dicionario_de_dados_renda_responsavel_20260508.xlsx",
        None,
        sem_copia="é só o dicionário dos dados; não faz falta para carregar",
    ),
    FonteMapa(
        "favelas",
        f"{_FAVELAS}/poligonos_FCUs_shp.zip",
        "poligonos_FCUs_shp.zip",
        None,
        _COPIA_FAVELAS,
    ),
    FonteMapa(
        "favelas_nao_setorizadas",
        f"{_FAVELAS}/FCUs_nao_setorizadas_shp_20260410.zip",
        "FCUs_nao_setorizadas_shp_20260410.zip",
        None,
        _COPIA_FAVELAS,
    ),
)

ENCHENTE = FonteMapa(
    "enchente",
    "https://zenodo.org/records/14617475/files/cheias_rhguaiba_2024_db_v14.gpkg?download=1",
    "cheias_rhguaiba_2024_db_v14.gpkg",
    None,
)


def _do_estado(uf: str) -> tuple[FonteMapa, ...]:
    codigo = UFS[uf]
    localidades = f"N3[{codigo}]|N6[N3[{codigo}]]"
    copia = setores_ipea(uf)
    return (
        FonteMapa(
            "setores",
            f"{_SETORES}/{uf}/{arquivo_setores(uf)}",
            arquivo_setores(uf),
            None,
            CopiaMapa(f"{_GITHUB}/ipeaGIT/geobr/releases/download/v1.7.0/{copia}", copia),
            uf=uf,
        ),
        FonteMapa(
            "crescimento",
            f"{_AGREGADOS}/4709/periodos/2022/variaveis/10605?localidades={localidades}",
            arquivo_crescimento(uf),
            None,
            uf=uf,
        ),
        FonteMapa(
            "ocasional",
            f"{_AGREGADOS}/4711/periodos/2022/variaveis/1000617"
            f"?localidades=N6[N3[{codigo}]]&classificacao=3[60003]",
            arquivo_ocasional(uf),
            None,
            uf=uf,
        ),
    )


def _osm(uf: str) -> FonteMapa:
    arquivo = arquivo_osm(uf)
    return FonteMapa("osm", f"{_GEOFABRIK}/{arquivo}", arquivo, 30)


def fontes_para(ufs: Sequence[str]) -> tuple[FonteMapa, ...]:
    """O que os estados precisam, sem repetir arquivo (o OSM do Sul serve RS e SC)."""
    siglas = [uf.upper() for uf in ufs]
    desconhecidas = [uf for uf in siglas if uf not in UFS]
    if desconhecidas:
        raise ValueError(f"estado desconhecido: {', '.join(desconhecidas)}")
    fontes = [*NACIONAIS]
    if "RS" in siglas:
        fontes.append(ENCHENTE)
    for uf in siglas:
        fontes.extend(_do_estado(uf))
    fontes.extend(_osm(uf) for uf in siglas)
    return tuple(dict.fromkeys(fontes))


class StatusDownloadMapa(StrEnum):
    BAIXADO = "baixado"
    JA_TINHA = "já tinha"
    COPIA = "baixado da cópia do IPEA"
    CONTINUA_COPIA = "continua a cópia do IPEA"
    SEM_COPIA = "sem cópia"
    ERRO = "erro"


ResultadoDownload = list[tuple[FonteMapa, StatusDownloadMapa, str | None]]


def falhou(resultado: ResultadoDownload) -> bool:
    """Faltou uma fonte necessária: nem o original nem a cópia vieram."""
    return any(status is StatusDownloadMapa.ERRO for _, status, _ in resultado)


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


@dataclass(frozen=True)
class _Falha:
    mensagem: str
    # O servidor não conectou ou não respondeu a tempo (um 404 não conta).
    servidor_fora: bool


def _mensagem(erro: Exception) -> str:
    # O Windows quebra a mensagem do erro de conexão em várias linhas: vira uma só.
    return " ".join(str(erro).split()) or erro.__class__.__name__


def _baixar(cliente: httpx.Client, url: str, destino: Path) -> _Falha | None:
    """Baixa para `.tmp` e troca no fim; devolve a falha, ou `None`."""
    temporario = destino.with_name(destino.name + ".tmp")
    try:
        with cliente.stream("GET", url) as resposta:
            if resposta.status_code != 200:
                return _Falha(f"o servidor respondeu {resposta.status_code}", False)
            destino.parent.mkdir(parents=True, exist_ok=True)
            with temporario.open("wb") as arquivo:
                for pedaco in resposta.iter_bytes():
                    arquivo.write(pedaco)
        temporario.replace(destino)
        return None
    except (httpx.ConnectError, httpx.TimeoutException) as erro:
        return _Falha(_mensagem(erro), True)
    except (httpx.HTTPError, OSError) as erro:
        return _Falha(_mensagem(erro), False)
    finally:
        temporario.unlink(missing_ok=True)


class _Rodada:
    """Os downloads de uma rodada: a pausa entre eles e os servidores que não responderam."""

    def __init__(
        self, cliente: httpx.Client, pausa_s: float, dormir: Callable[[float], None]
    ) -> None:
        self.cliente, self.pausa_s, self.dormir = cliente, pausa_s, dormir
        self.tentou = False
        self.fora: set[str] = set()

    def baixar(self, url: str, destino: Path) -> _Falha | None:
        servidor = httpx.URL(url).host
        if servidor in self.fora:
            return _Falha(f"{servidor} não respondeu antes, nesta rodada", True)
        if self.tentou:
            self.dormir(self.pausa_s)
        self.tentou = True
        falha = _baixar(self.cliente, url, destino)
        if falha and falha.servidor_fora:
            self.fora.add(servidor)
        return falha


def _sem_original(
    rodada: _Rodada, fonte: FonteMapa, pasta: Path, falha: _Falha
) -> tuple[StatusDownloadMapa, str]:
    if fonte.reserva is None:
        if fonte.sem_copia is not None:
            return StatusDownloadMapa.SEM_COPIA, fonte.sem_copia
        return StatusDownloadMapa.ERRO, falha.mensagem
    copia = pasta / fonte.reserva.arquivo
    motivo = f"IBGE: {falha.mensagem}"
    if copia.exists():
        return StatusDownloadMapa.CONTINUA_COPIA, f"{motivo}. Cópia: {fonte.reserva.arquivo}"
    falha_copia = rodada.baixar(fonte.reserva.url, copia)
    if falha_copia:
        return StatusDownloadMapa.ERRO, f"{motivo}. Cópia do IPEA: {falha_copia.mensagem}"
    return StatusDownloadMapa.COPIA, f"{motivo}. Cópia: {fonte.reserva.arquivo}"


def _apagar_copias_sem_uso(pasta: Path, fontes: Sequence[FonteMapa]) -> None:
    """Apaga a cópia cujos originais estão todos na pasta: ela não serve mais."""
    for copia in {f.reserva.arquivo for f in fontes if f.reserva}:
        originais = [f for f in fontes if f.reserva and f.reserva.arquivo == copia]
        if all((pasta / f.arquivo).exists() for f in originais):
            (pasta / copia).unlink(missing_ok=True)


def baixar_fontes(
    cliente: httpx.Client,
    pasta: Path,
    agora: datetime,
    fontes: Sequence[FonteMapa],
    pausa_s: float = 5,
    dormir: Callable[[float], None] = time.sleep,
) -> ResultadoDownload:
    """Baixa o que falta ou venceu. O terceiro item é a mensagem (erro, cópia ou o que falta)."""
    resultado: ResultadoDownload = []
    rodada = _Rodada(cliente, pausa_s, dormir)
    for fonte in fontes:
        destino = pasta / fonte.arquivo
        if _em_dia(destino, fonte, agora):
            resultado.append((fonte, StatusDownloadMapa.JA_TINHA, None))
            continue
        falha = rodada.baixar(fonte.url, destino)
        if falha is None:
            resultado.append((fonte, StatusDownloadMapa.BAIXADO, None))
        elif destino.exists():
            # Fonte que renova (OSM): o arquivo vencido continua valendo.
            resultado.append((fonte, StatusDownloadMapa.ERRO, falha.mensagem))
        else:
            resultado.append((fonte, *_sem_original(rodada, fonte, pasta, falha)))
    _apagar_copias_sem_uso(pasta, fontes)
    return resultado
