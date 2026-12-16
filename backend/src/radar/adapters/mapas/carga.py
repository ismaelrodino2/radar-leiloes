"""Carga dos mapas no schema `mapas` do PostGIS.

Os mapas em gpkg, shp e pbf chegam aqui já convertidos pelo GDAL (num container) em CSV com a
geometria em WKT, SRID 4326. O CSV entra por `COPY` numa tabela temporária e dali vai para a
tabela final. Cada `carregar_*` troca todo o conteúdo da sua tabela e devolve quantas linhas
gravou; quem chama abre a transação.
"""

import csv
import io
import json
import zipfile
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import IO, Any

from sqlalchemy import Connection, text

from radar.core.geocodificacao import chave_cidade, chave_logradouro

# Arquivo em `mapas.fontes` de uma fonte que veio da cópia do IPEA, não do IBGE.
PREFIXO_IPEA = "IPEA: "
NOMES_FONTES = ("enderecos", "municipios", "setores", "renda", "favelas", "enchente", "comercio")

# Polígono do mapa pode vir inválido (auto-interseção): ST_MakeValid conserta.
_POLIGONO = "ST_MakeValid(ST_GeomFromText(t.wkt, 4326))"
_SIGILO = {"", "x", ".", "-", "..", "..."}


def _cursor(conexao: Connection) -> Any:
    # O COPY do pg8000 precisa do cursor do driver, na mesma conexão (e transação) do SQLAlchemy.
    return conexao.connection.dbapi_connection.cursor()  # type: ignore[union-attr]


def _copiar(conexao: Connection, tabela: str, colunas: Sequence[str], dados: IO[bytes]) -> None:
    """Cria a tabela temporária (só texto) e copia o CSV com cabeçalho para ela."""
    definicao = ", ".join(f'"{c}" text' for c in colunas)
    conexao.execute(text(f"DROP TABLE IF EXISTS {tabela}"))
    conexao.execute(text(f"CREATE TEMP TABLE {tabela} ({definicao}) ON COMMIT DROP"))
    nomes = ", ".join(f'"{c}"' for c in colunas)
    _cursor(conexao).execute(
        f"COPY {tabela} ({nomes}) FROM STDIN WITH (FORMAT csv, HEADER true)", stream=dados
    )


def _copiar_csv(conexao: Connection, caminho: Path, tabela: str) -> list[str]:
    """Copia um CSV do GDAL; as colunas são as do cabeçalho, em minúsculas.

    Com `GEOMETRY=AS_WKT` a geometria é sempre a primeira coluna, mas o nome dela varia
    ("WKT" no shapefile, "geom" no gpkg): ela vira sempre `wkt`.
    """
    with caminho.open("rb") as arquivo:
        cabecalho = arquivo.readline().decode("utf-8-sig")
    colunas = [c.strip().lower() for c in next(csv.reader([cabecalho]))]
    colunas[0] = "wkt"
    with caminho.open("rb") as arquivo:
        _copiar(conexao, tabela, colunas, arquivo)
    return colunas


def _copiar_linhas(
    conexao: Connection, tabela: str, colunas: Sequence[str], linhas: Iterable[Sequence[object]]
) -> None:
    buffer = io.StringIO()
    escritor = csv.writer(buffer)
    escritor.writerow(colunas)
    for linha in linhas:
        escritor.writerow(["" if v is None else v for v in linha])
    _copiar(conexao, tabela, colunas, io.BytesIO(buffer.getvalue().encode("utf-8")))


def registrar_fonte(
    conexao: Connection, nome: str, arquivo: str, linhas: int, agora: datetime
) -> None:
    conexao.execute(
        text(
            "INSERT INTO mapas.fontes (nome, arquivo, linhas, carregada_em) "
            "VALUES (:nome, :arquivo, :linhas, :agora) "
            "ON CONFLICT (nome) DO UPDATE SET arquivo = excluded.arquivo, "
            "linhas = excluded.linhas, carregada_em = excluded.carregada_em"
        ),
        {"nome": nome, "arquivo": arquivo, "linhas": linhas, "agora": agora},
    )


def _codigo_sql(coluna: str) -> str:
    # A cópia do IPEA grava os códigos como número real (430003405000001.0): voltam a ser texto.
    return f"trunc({coluna}::numeric)::bigint::text"


def carregar_setores(conexao: Connection, csv_wkt: Path) -> int:
    """Colunas `WKT,codigo,municipio,situacao`; urbano é a situação que começa com "urbana".

    Polígono sem município (as lagoas, na malha original do IBGE) não entra, e o setor que vem
    em várias linhas (pedaços) é gravado uma vez, com os pedaços juntos.
    """
    _copiar_csv(conexao, csv_wkt, "_setores")
    conexao.execute(text("DELETE FROM mapas.setores"))
    return conexao.execute(
        text(
            "INSERT INTO mapas.setores (codigo, municipio, urbano, geom) "
            f"SELECT {_codigo_sql('t.codigo')}, min({_codigo_sql('t.municipio')}), "
            "bool_or(lower(t.situacao) LIKE 'urban%'), "
            f"ST_Multi(ST_CollectionExtract(ST_Union({_POLIGONO}), 3)) FROM _setores t "
            # A malha original traz as lagoas como polígonos sem município: ficam de fora.
            "WHERE nullif(trim(t.municipio), '') IS NOT NULL "
            # E alguns setores em mais de uma linha: os pedaços viram um setor só.
            f"GROUP BY {_codigo_sql('t.codigo')}"
        )
    ).rowcount


def _decimal(valor: str) -> Decimal | None:
    limpo = valor.strip()
    if limpo.lower() in _SIGILO:
        return None
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    try:
        return Decimal(limpo)
    except InvalidOperation:
        return None


def _csv_do_zip(caminho: Path, encoding: str, separador: str) -> Iterator[dict[str, str]]:
    with zipfile.ZipFile(caminho) as pacote:
        nome = next(n for n in pacote.namelist() if n.lower().endswith(".csv"))
        with pacote.open(nome) as bruto:
            yield from csv.DictReader(
                io.TextIOWrapper(bruto, encoding=encoding, newline=""), delimiter=separador
            )


# Renda do responsável, agregados do Censo 2022 (dicionário
# `dicionario_de_dados_renda_responsavel_20260508.xlsx`), conferidos no arquivo real.
ENCODING_RENDA = "utf-8"
# O CSV por município vem em Latin-1 (nomes como "Espigão D'Oeste"), diferente do por setor.
ENCODING_RENDA_MUNICIPIOS = "latin-1"
SEPARADOR_RENDA = ";"
COLUNA_CODIGO_SETOR = "CD_SETOR"
COLUNA_CODIGO_MUNICIPIO = "CD_MUN"
COLUNA_RENDA_MEDIA = "V06004"
# Pessoas responsáveis por domicílio: o peso do setor na média da cidade.
COLUNA_RESPONSAVEIS = "V06001"


@dataclass(frozen=True)
class LinhaRenda:
    codigo: str
    responsaveis: int | None
    renda: Decimal | None


def ler_renda(
    zip_csv: Path, coluna_codigo: str, coluna_renda: str
) -> Iterator[tuple[str, Decimal | None]]:
    """Código e renda média do CSV do IBGE por município; sigilo ("X", vazio) vira `None`."""
    for linha in _csv_do_zip(zip_csv, ENCODING_RENDA_MUNICIPIOS, SEPARADOR_RENDA):
        yield linha[coluna_codigo].strip(), _decimal(linha.get(coluna_renda) or "")


def ler_renda_completa(zip_csv: Path) -> Iterator[LinhaRenda]:
    """Código, responsáveis e renda média dos setores, do CSV do IBGE."""
    for linha in _csv_do_zip(zip_csv, ENCODING_RENDA, SEPARADOR_RENDA):
        yield LinhaRenda(
            linha[COLUNA_CODIGO_SETOR].strip(),
            _inteiro(linha.get(COLUNA_RESPONSAVEIS) or ""),
            _decimal(linha.get(COLUNA_RENDA_MEDIA) or ""),
        )


_CENTAVO = Decimal("0.01")


def renda_municipios_pelos_setores(
    linhas: Iterable[LinhaRenda],
) -> Iterator[tuple[str, Decimal | None]]:
    """Renda média da cidade pela média dos setores, ponderada pelos responsáveis.

    É uma aproximação da média que o IBGE publica por município: os setores em sigilo ficam de
    fora. Entra quando o arquivo de municípios do IBGE não veio.
    """
    somas: dict[str, tuple[Decimal, int]] = {}
    for linha in linhas:
        if linha.renda is None or not linha.responsaveis:
            continue
        municipio = linha.codigo[:7]
        total, pessoas = somas.get(municipio, (Decimal(0), 0))
        somas[municipio] = (total + linha.renda * linha.responsaveis, pessoas + linha.responsaveis)
    for municipio, (total, pessoas) in somas.items():
        yield municipio, (total / pessoas).quantize(_CENTAVO, ROUND_HALF_UP)


def atualizar_medianas(conexao: Connection) -> None:
    """Mediana da renda dos setores de cada município: a régua da renda relativa do setor."""
    conexao.execute(
        text(
            "UPDATE mapas.municipios m SET mediana_renda_setores = x.mediana FROM ("
            " SELECT municipio, percentile_cont(0.5) WITHIN GROUP (ORDER BY renda_media) AS mediana"
            " FROM mapas.setores WHERE renda_media IS NOT NULL GROUP BY municipio"
            ") x WHERE m.codigo = x.municipio"
        )
    )


def carregar_renda_setores(
    conexao: Connection, linhas: Iterable[tuple[str, Decimal | None]]
) -> int:
    """Grava a renda média nos setores já carregados; devolve quantos setores foram achados."""
    _copiar_linhas(conexao, "_renda", ("codigo", "renda"), linhas)
    conexao.execute(text("UPDATE mapas.setores SET renda_media = NULL"))
    gravados = conexao.execute(
        text(
            "UPDATE mapas.setores s SET renda_media = NULLIF(r.renda, '')::numeric "
            "FROM _renda r WHERE s.codigo = r.codigo"
        )
    ).rowcount
    atualizar_medianas(conexao)
    return gravados


def _carregar_geometrias(conexao: Connection, tabela: str, csvs: Sequence[Path]) -> int:
    conexao.execute(text(f"DELETE FROM mapas.{tabela}"))
    total = 0
    for indice, caminho in enumerate(csvs):
        temporaria = f"_geom_{indice}"
        _copiar_csv(conexao, caminho, temporaria)
        total += conexao.execute(
            text(
                f"INSERT INTO mapas.{tabela} (geom) SELECT {_POLIGONO} "
                f"FROM {temporaria} t WHERE t.wkt IS NOT NULL AND t.wkt <> ''"
            )
        ).rowcount
    return total


def carregar_favelas(conexao: Connection, csvs: Sequence[Path]) -> int:
    """Favelas e comunidades urbanas: polígonos e as pequenas não setorizadas."""
    return _carregar_geometrias(conexao, "favelas", csvs)


def carregar_favelas_wkb(conexao: Connection, wkb_hex: Iterable[str]) -> int:
    """Favelas da cópia do IPEA: WKB em SIRGAS 2000 (EPSG 4674), convertido para WGS 84."""
    _copiar_linhas(conexao, "_favelas_wkb", ("wkb",), ((w,) for w in wkb_hex))
    conexao.execute(text("DELETE FROM mapas.favelas"))
    return conexao.execute(
        text(
            "INSERT INTO mapas.favelas (geom) SELECT ST_MakeValid(ST_Transform("
            "ST_GeomFromWKB(decode(t.wkb, 'hex'), 4674), 4326)) FROM _favelas_wkb t"
        )
    ).rowcount


def carregar_enchente(conexao: Connection, manchas: Path, cobertura: Path) -> tuple[int, int]:
    """Mancha observada em maio de 2024 e a área que o mapa cobre."""
    return (
        _carregar_geometrias(conexao, "enchente", [manchas]),
        _carregar_geometrias(conexao, "enchente_cobertura", [cobertura]),
    )


def carregar_comercio(conexao: Connection, csvs: Sequence[Path]) -> int:
    """Colunas `WKT,shop,amenity,leisure`; shopping (`shop=mall`) vale 10, o resto vale 1."""
    conexao.execute(text("DELETE FROM mapas.comercio"))
    total = 0
    for indice, caminho in enumerate(csvs):
        temporaria = f"_comercio_{indice}"
        _copiar_csv(conexao, caminho, temporaria)
        total += conexao.execute(
            text(
                "INSERT INTO mapas.comercio (peso, geom) "
                "SELECT CASE WHEN t.shop = 'mall' THEN 10 ELSE 1 END, "
                "ST_PointOnSurface(ST_GeomFromText(t.wkt, 4326)) "
                f"FROM {temporaria} t WHERE t.wkt IS NOT NULL AND t.wkt <> ''"
            )
        ).rowcount
    return total


# CNEFE 2022 (dicionário `Dicionario_CNEFE_Censo_2022.xls`). Separador e encoding conferidos no
# arquivo real (plano 11, Task 11).
ENCODING_CNEFE = "utf-8"
SEPARADOR_CNEFE = ";"
# NV_GEO_COORD: 1 original, 2 apartamentos do mesmo número, 3 estimada; 4 a 6 são a face de
# quadra, a localidade ou o setor: largos demais para dizer se o imóvel fica perto de uma vila.
NIVEL_MAXIMO_CNEFE = 3


@dataclass(frozen=True)
class LinhaCnefe:
    municipio: str
    logradouro: str
    numero: int | None
    localidade: str
    lon: float
    lat: float


def _inteiro(valor: str) -> int | None:
    try:
        return int(valor.strip()) or None
    except ValueError:
        return None


def _real(valor: str) -> float | None:
    try:
        return float(valor.strip().replace(",", "."))
    except ValueError:
        return None


def ler_cnefe(zip_csv: Path) -> Iterator[LinhaCnefe]:
    """Endereços do CNEFE com coordenada precisa, lidos em fluxo de dentro do zip."""
    for linha in _csv_do_zip(zip_csv, ENCODING_CNEFE, SEPARADOR_CNEFE):
        nivel = _inteiro(linha.get("NV_GEO_COORD") or "")
        lon, lat = _real(linha.get("LONGITUDE") or ""), _real(linha.get("LATITUDE") or "")
        if nivel is None or nivel > NIVEL_MAXIMO_CNEFE or lon is None or lat is None:
            continue
        nome = " ".join(
            linha.get(c) or "" for c in ("NOM_TIPO_SEGLOGR", "NOM_TITULO_SEGLOGR", "NOM_SEGLOGR")
        )
        logradouro = chave_logradouro(nome)
        if not logradouro:
            continue
        yield LinhaCnefe(
            linha["COD_MUNICIPIO"].strip(),
            logradouro,
            _inteiro(linha.get("NUM_ENDERECO") or ""),
            chave_cidade(linha.get("DSC_LOCALIDADE") or ""),
            lon,
            lat,
        )


def carregar_enderecos(conexao: Connection, linhas: Iterable[LinhaCnefe]) -> int:
    """Um ponto por número: os apartamentos do mesmo número viram a média deles."""
    _copiar_linhas(
        conexao,
        "_enderecos",
        ("municipio", "logradouro", "numero", "localidade", "lon", "lat"),
        ((e.municipio, e.logradouro, e.numero, e.localidade, e.lon, e.lat) for e in linhas),
    )
    conexao.execute(text("DELETE FROM mapas.enderecos"))
    return conexao.execute(
        text(
            "INSERT INTO mapas.enderecos (municipio, logradouro, numero, localidade, lon, lat) "
            # No COPY, texto vazio vira NULL; endereço sem localidade fica com "".
            "SELECT municipio, logradouro, NULLIF(numero, '')::integer, COALESCE(localidade, ''), "
            "avg(lon::float8), avg(lat::float8) FROM _enderecos GROUP BY 1, 2, 3, 4"
        )
    ).rowcount


def ler_ibge_agregado(caminho: Path) -> dict[str, tuple[str, Decimal | None]]:
    """Código da localidade → (nome sem " - RS", valor de 2022), da API de agregados do IBGE."""
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    valores: dict[str, tuple[str, Decimal | None]] = {}
    for serie in dados[0]["resultados"][0]["series"]:
        localidade = serie["localidade"]
        nome = str(localidade["nome"]).removesuffix(" - RS")
        valores[str(localidade["id"])] = (nome, _decimal(str(serie["serie"].get("2022") or "")))
    return valores


def carregar_municipios(
    conexao: Connection,
    crescimento: Path,
    ocasional: Path,
    renda: Iterable[tuple[str, Decimal | None]],
) -> int:
    """Municípios do RS (nome, chave, crescimento, uso ocasional, renda) e as réguas do RS."""
    taxas = ler_ibge_agregado(crescimento)
    ocasionais = ler_ibge_agregado(ocasional)
    rendas = dict(renda)
    municipios = [
        (codigo, nome, chave_cidade(nome), taxa, ocasionais.get(codigo, ("", None))[1])
        for codigo, (nome, taxa) in taxas.items()
        if len(codigo) == 7
    ]
    _copiar_linhas(
        conexao,
        "_municipios",
        ("codigo", "nome", "chave", "crescimento", "ocasional", "renda"),
        ((*m, rendas.get(m[0])) for m in municipios),
    )
    conexao.execute(text("DELETE FROM mapas.municipios"))
    gravados = conexao.execute(
        text(
            "INSERT INTO mapas.municipios (codigo, nome, chave, crescimento_pct, "
            "uso_ocasional_pct, renda_media) SELECT codigo, nome, chave, "
            "NULLIF(crescimento, '')::numeric, NULLIF(ocasional, '')::numeric, "
            "NULLIF(renda, '')::numeric FROM _municipios"
        )
    ).rowcount
    uf = next((taxa for codigo, (_, taxa) in taxas.items() if len(codigo) == 2), None)
    conexao.execute(text("DELETE FROM mapas.referencias"))
    conexao.execute(
        text(
            "INSERT INTO mapas.referencias (chave, valor) VALUES "
            "('crescimento_uf_pct', :uf), ('mediana_renda_municipios', ("
            " SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY renda_media)"
            " FROM mapas.municipios WHERE renda_media IS NOT NULL))"
        ),
        {"uf": uf},
    )
    atualizar_medianas(conexao)
    return gravados
