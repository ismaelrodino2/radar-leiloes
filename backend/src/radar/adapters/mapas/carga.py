"""Carga dos mapas no schema `mapas` do PostGIS.

Os mapas em gpkg, shp e pbf chegam aqui já convertidos pelo GDAL (num container) em CSV com a
geometria em WKT, SRID 4326. O CSV entra por `COPY` numa tabela temporária e dali vai para a
tabela final. Cada `carregar_*` troca todo o conteúdo da sua tabela e devolve quantas linhas
gravou; quem chama abre a transação.
"""

import csv
import io
import zipfile
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import IO, Any

from sqlalchemy import Connection, text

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
    """Copia um CSV do GDAL; as colunas são as do cabeçalho, em minúsculas."""
    with caminho.open("rb") as arquivo:
        cabecalho = arquivo.readline().decode("utf-8-sig")
    colunas = [c.strip().lower() for c in next(csv.reader([cabecalho]))]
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


def carregar_setores(conexao: Connection, csv_wkt: Path) -> int:
    """Colunas `WKT,codigo,municipio,situacao`; urbano é a situação que começa com "urbana"."""
    _copiar_csv(conexao, csv_wkt, "_setores")
    conexao.execute(text("DELETE FROM mapas.setores"))
    return conexao.execute(
        text(
            "INSERT INTO mapas.setores (codigo, municipio, urbano, geom) "
            "SELECT t.codigo, t.municipio, lower(t.situacao) LIKE 'urban%', "
            f"ST_Multi(ST_CollectionExtract({_POLIGONO}, 3)) FROM _setores t"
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


ENCODING_RENDA = "utf-8"
SEPARADOR_RENDA = ";"


def ler_renda(
    zip_csv: Path, coluna_codigo: str, coluna_renda: str
) -> Iterator[tuple[str, Decimal | None]]:
    """Código e renda média do CSV do IBGE; valor em sigilo ("X", vazio) vira `None`."""
    for linha in _csv_do_zip(zip_csv, ENCODING_RENDA, SEPARADOR_RENDA):
        yield linha[coluna_codigo].strip(), _decimal(linha.get(coluna_renda) or "")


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
