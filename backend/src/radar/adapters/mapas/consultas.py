"""Consultas espaciais no schema `mapas`: acha o município e a rua e mede os sinais de um ponto.

Sinal cuja fonte não foi carregada volta como `None` ("não verificado"), nunca como zero: sem o
OSM carregado, zero comércio seria uma mentira.
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import Connection, text

from radar.adapters.mapas.carga import PREFIXO_IPEA
from radar.core.geocodificacao import Candidato, chave_cidade
from radar.core.localizacao import Ponto, SinaisCidade, SinaisLocalizacao
from radar.core.municipios import UFS

DISTANCIA_COMERCIO_M = 1000
_PONTO = "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)"
_MILESIMO = Decimal("0.001")
_CENTESIMO = Decimal("0.01")


def fontes_carregadas(conexao: Connection) -> set[str]:
    return set(conexao.execute(text("SELECT nome FROM mapas.fontes")).scalars())


def enderecos_da_reserva(conexao: Connection) -> bool:
    """Os endereços carregados vieram da cópia do IPEA (precisão reduzida)?"""
    arquivo = conexao.execute(
        text("SELECT arquivo FROM mapas.fontes WHERE nome = 'enderecos'")
    ).scalar()
    return arquivo is not None and str(arquivo).startswith(PREFIXO_IPEA)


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


def candidatos(conexao: Connection, municipio: str, logradouro: str) -> list[Candidato]:
    linhas = conexao.execute(
        text(
            "SELECT numero, localidade, lon, lat FROM mapas.enderecos "
            "WHERE municipio = :municipio AND logradouro = :logradouro"
        ),
        {"municipio": municipio, "logradouro": logradouro},
    )
    return [
        Candidato(numero, localidade, Ponto(lon, lat)) for numero, localidade, lon, lat in linhas
    ]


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


def _cidade(conexao: Connection, municipio: str) -> SinaisCidade | None:
    referencias: dict[str, Any] = {
        chave: valor
        for chave, valor in conexao.execute(text("SELECT chave, valor FROM mapas.referencias"))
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
    uf = referencias.get("crescimento_uf_pct")
    acima = None if crescimento is None or uf is None else Decimal(crescimento) - Decimal(uf)
    return SinaisCidade(
        None if acima is None else acima.quantize(_CENTESIMO, ROUND_HALF_UP),
        ocasional,
        _razao(renda, referencias.get("mediana_renda_municipios")),
    )


def medir(conexao: Connection, ponto: Ponto, municipio: str) -> SinaisLocalizacao:
    """Os seis sinais da spec 6.4 no ponto, com as fontes que estiverem carregadas."""
    fontes = fontes_carregadas(conexao)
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
        cidade=_cidade(conexao, municipio) if "municipios" in fontes else None,
    )
