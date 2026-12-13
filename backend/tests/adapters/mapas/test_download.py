import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from radar.adapters.download_caixa import USER_AGENT
from radar.adapters.mapas.download import (
    FONTES,
    FonteMapa,
    StatusDownloadMapa,
    baixar_fontes,
    criar_cliente_mapas,
)

AGORA = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
FIXA = FonteMapa("setores", "https://exemplo.test/setores.gpkg", "setores.gpkg", None)
MENSAL = FonteMapa("osm", "https://exemplo.test/sul.osm.pbf", "sul.osm.pbf", 30)


class Pausas:
    def __init__(self) -> None:
        self.feitas: list[float] = []

    def __call__(self, segundos: float) -> None:
        self.feitas.append(segundos)


def cliente(responder: httpx.MockTransport) -> httpx.Client:
    return criar_cliente_mapas(transport=responder)


def ok(pedidos: list[httpx.Request] | None = None) -> httpx.MockTransport:
    def responder(pedido: httpx.Request) -> httpx.Response:
        if pedidos is not None:
            pedidos.append(pedido)
        return httpx.Response(200, content=b"conteudo novo")

    return httpx.MockTransport(responder)


def test_baixa_grava_e_usa_o_user_agent(tmp_path: Path) -> None:
    pedidos: list[httpx.Request] = []
    pausas = Pausas()
    resultado = baixar_fontes(cliente(ok(pedidos)), tmp_path, AGORA, [FIXA, MENSAL], 5, pausas)
    assert [(f.nome, s) for f, s, _ in resultado] == [
        ("setores", StatusDownloadMapa.BAIXADO),
        ("osm", StatusDownloadMapa.BAIXADO),
    ]
    assert (tmp_path / "setores.gpkg").read_bytes() == b"conteudo novo"
    assert pedidos[0].headers["User-Agent"] == USER_AGENT
    assert pausas.feitas == [5]


def test_nao_baixa_de_novo_o_que_ja_tem(tmp_path: Path) -> None:
    (tmp_path / "setores.gpkg").write_bytes(b"antigo")
    (tmp_path / "sul.osm.pbf").write_bytes(b"antigo")
    pausas = Pausas()
    resultado = baixar_fontes(cliente(ok()), tmp_path, AGORA, [FIXA, MENSAL], 5, pausas)
    assert {s for _, s, _ in resultado} == {StatusDownloadMapa.JA_TINHA}
    assert pausas.feitas == []


def test_osm_vencido_baixa_de_novo(tmp_path: Path) -> None:
    antigo = tmp_path / "sul.osm.pbf"
    antigo.write_bytes(b"antigo")
    vencido = (AGORA - timedelta(days=31)).timestamp()
    os.utime(antigo, (vencido, vencido))
    resultado = baixar_fontes(cliente(ok()), tmp_path, AGORA, [MENSAL], 5, Pausas())
    assert resultado[0][1] is StatusDownloadMapa.BAIXADO
    assert antigo.read_bytes() == b"conteudo novo"


def test_erro_http_mantem_o_antigo(tmp_path: Path) -> None:
    antigo = tmp_path / "sul.osm.pbf"
    antigo.write_bytes(b"antigo")
    os.utime(antigo, (0, 0))
    falha = httpx.MockTransport(lambda r: httpx.Response(500))
    resultado = baixar_fontes(cliente(falha), tmp_path, AGORA, [MENSAL], 5, Pausas())
    assert resultado[0][1] is StatusDownloadMapa.ERRO
    assert "500" in (resultado[0][2] or "")
    assert antigo.read_bytes() == b"antigo"


class Quebra(httpx.SyncByteStream):
    def __iter__(self) -> Iterator[bytes]:
        yield b"primeiro pedaco"
        raise httpx.ReadError("a conexão caiu")


def test_conexao_que_cai_no_meio_nao_deixa_lixo(tmp_path: Path) -> None:
    antigo = tmp_path / "sul.osm.pbf"
    antigo.write_bytes(b"antigo")
    os.utime(antigo, (0, 0))
    quebra = httpx.MockTransport(lambda r: httpx.Response(200, stream=Quebra()))
    resultado = baixar_fontes(cliente(quebra), tmp_path, AGORA, [MENSAL, FIXA], 5, Pausas())
    assert resultado[0][1] is StatusDownloadMapa.ERRO
    assert resultado[1][1] is StatusDownloadMapa.ERRO
    assert antigo.read_bytes() == b"antigo"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["sul.osm.pbf"]


def test_fontes_tem_nomes_e_arquivos_unicos() -> None:
    assert len({f.nome for f in FONTES}) == len(FONTES)
    assert len({f.arquivo for f in FONTES}) == len(FONTES)
    assert all(f.url.startswith("https://") for f in FONTES)
    assert not any("caixa.gov.br" in f.url for f in FONTES)
