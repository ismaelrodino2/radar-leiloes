"""Consultas espaciais no schema `mapas`: acha o município e a rua e mede os sinais de um ponto.

Sinal cuja fonte não foi carregada para o estado do ponto volta como `None` ("não verificado"),
nunca como zero: sem o OSM carregado, zero comércio seria uma mentira. As consultas espaciais não
filtram por estado: o comércio e a favela do outro lado da divisa também estão a pé.
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import Connection, text

from radar.core.geocodificacao import chave_cidade
from radar.core.localizacao import Ponto, SinaisCidade, SinaisLocalizacao
from radar.core.municipios import UFS

DISTANCIA_COMERCIO_M = 1000
_PONTO = "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)"
_MILESIMO = Decimal("0.001")
_CENTESIMO = Decimal("0.01")
_SIGLA_POR_CODIGO = {codigo: sigla for sigla, codigo in UFS.items()}


def fontes_carregadas(conexao: Connection, uf: str) -> set[str]:
    """As fontes carregadas para o estado."""
    return set(
        conexao.execute(
            text("SELECT nome FROM mapas.fontes WHERE uf = :uf"), {"uf": uf.upper()}
        ).scalars()
    )


def ufs_com_mapa(conexao: Connection) -> frozenset[str]:
    """Os estados com os municípios carregados: sem eles, nada do estado é medido."""
    return frozenset(
        conexao.execute(text("SELECT uf FROM mapas.fontes WHERE nome = 'municipios'")).scalars()
    )


def versao_mapas(conexao: Connection) -> str | None:
    """Momento da carga mais recente, em ISO; `None` se nenhum mapa foi carregado."""
    carregada = conexao.execute(text("SELECT max(carregada_em) FROM mapas.fontes")).scalar()
    return None if carregada is None else str(carregada.isoformat())


def municipio_por_nome(conexao: Connection, uf: str, cidade: str) -> str | None:
    """Código IBGE da cidade dentro da UF: o prefixo do código é o da UF (43 = RS)."""
    prefixo = UFS.get(uf)
    if prefixo is None:
        return None
    return conexao.execute(
        text(
            "SELECT codigo FROM mapas.municipios "
            "WHERE chave = :chave AND codigo LIKE :prefixo || '%'"
        ),
        {"chave": chave_cidade(cidade), "prefixo": prefixo},
    ).scalar()


def cidades_com_mapa(conexao: Connection) -> set[tuple[str, str]]:
    """(prefixo da UF no IBGE, cidade) de tudo que `municipio_por_nome` acharia."""
    linhas = conexao.execute(text("SELECT codigo, chave FROM mapas.municipios"))
    return {(codigo[:2], chave) for codigo, chave in linhas}


def _razao(parte: Any, todo: Any) -> Decimal | None:
    if parte is None or todo is None or Decimal(todo) == 0:
        return None
    return (Decimal(parte) / Decimal(todo)).quantize(_MILESIMO, ROUND_HALF_UP)


def _comercio(conexao: Connection, parametros: dict[str, float]) -> int:
    soma = conexao.execute(
        text(
            "SELECT COALESCE(SUM(peso), 0) FROM mapas.comercio "
            f"WHERE ST_DWithin(geom::geography, {_PONTO}::geography, :raio)"
        ),
        {**parametros, "raio": DISTANCIA_COMERCIO_M},
    ).scalar()
    return int(soma or 0)


def _vila(conexao: Connection, parametros: dict[str, float]) -> int | None:
    # O operador <-> usa o índice para achar os polígonos mais perto (em graus); a distância
    # de verdade, em metros, sai da geografia.
    distancia = conexao.execute(
        text(
            f"SELECT min(ST_Distance(f.geom::geography, {_PONTO}::geography)) FROM ("
            f" SELECT geom FROM mapas.favelas ORDER BY geom <-> {_PONTO} LIMIT 5) f"
        ),
        parametros,
    ).scalar()
    return None if distancia is None else round(float(distancia))


def _enchente(conexao: Connection, parametros: dict[str, float]) -> bool | None:
    coberto = conexao.execute(
        text(
            "SELECT EXISTS (SELECT 1 FROM mapas.enchente_cobertura "
            f"WHERE ST_Intersects(geom, {_PONTO}))"
        ),
        parametros,
    ).scalar()
    if not coberto:
        return None
    return bool(
        conexao.execute(
            text(
                f"SELECT EXISTS (SELECT 1 FROM mapas.enchente WHERE ST_Intersects(geom, {_PONTO}))"
            ),
            parametros,
        ).scalar()
    )


def _cidade(conexao: Connection, municipio: str, uf: str) -> SinaisCidade | None:
    """A cidade comparada com as réguas do próprio estado."""
    referencias: dict[str, Any] = {
        chave: valor
        for chave, valor in conexao.execute(
            text("SELECT chave, valor FROM mapas.referencias WHERE uf = :uf"), {"uf": uf}
        )
    }
    linha = conexao.execute(
        text(
            "SELECT crescimento_pct, uso_ocasional_pct, renda_media FROM mapas.municipios "
            "WHERE codigo = :codigo"
        ),
        {"codigo": municipio},
    ).first()
    if linha is None:
        return None
    crescimento, ocasional, renda = linha
    taxa_uf = referencias.get("crescimento_uf_pct")
    acima = (
        None if crescimento is None or taxa_uf is None else Decimal(crescimento) - Decimal(taxa_uf)
    )
    return SinaisCidade(
        None if acima is None else acima.quantize(_CENTESIMO, ROUND_HALF_UP),
        ocasional,
        _razao(renda, referencias.get("mediana_renda_municipios")),
    )


def medir(
    conexao: Connection, ponto: Ponto, municipio: str, uf: str | None = None
) -> SinaisLocalizacao:
    """Os seis sinais da spec 6.4 no ponto, com as fontes carregadas do estado.

    Sem `uf`, o estado vem do código do município (os dois primeiros dígitos).
    """
    uf = (uf or _SIGLA_POR_CODIGO.get(municipio[:2], "")).upper()
    fontes = fontes_carregadas(conexao, uf)
    parametros = {"lon": ponto.lon, "lat": ponto.lat}
    setor = conexao.execute(
        text(
            "SELECT s.urbano, s.renda_media, m.mediana_renda_setores FROM mapas.setores s "
            "LEFT JOIN mapas.municipios m ON m.codigo = s.municipio "
            f"WHERE ST_Intersects(s.geom, {_PONTO}) LIMIT 1"
        ),
        parametros,
    ).first()
    tem_setores = "setores" in fontes and setor is not None
    return SinaisLocalizacao(
        comercio=_comercio(conexao, parametros) if "comercio" in fontes else None,
        renda_relativa=(
            _razao(setor[1], setor[2]) if tem_setores and setor and "renda" in fontes else None
        ),
        distancia_vila_m=_vila(conexao, parametros) if "favelas" in fontes else None,
        enchente=_enchente(conexao, parametros) if "enchente" in fontes else None,
        urbano=setor[0] if tem_setores and setor else None,
        cidade=_cidade(conexao, municipio, uf) if "municipios" in fontes else None,
    )
