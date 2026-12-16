import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from radar.adapters.download_caixa import USER_AGENT
from radar.adapters.mapas.download import (
    CopiaMapa,
    FonteMapa,
    StatusDownloadMapa,
    baixar_fontes,
    criar_cliente_mapas,
    falhou,
    fontes_para,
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


QUATRO = fontes_para(["RS", "SP", "MG", "SC"])


def test_fontes_tem_nomes_e_arquivos_unicos() -> None:
    sem_osm = [f for f in QUATRO if f.nome != "osm"]
    assert len({(f.nome, f.uf) for f in sem_osm}) == len(sem_osm)
    assert len({f.arquivo for f in QUATRO}) == len(QUATRO)
    assert all(f.url.startswith("https://") for f in QUATRO)
    assert not any("caixa.gov.br" in f.url for f in QUATRO)


def test_sem_cnefe_os_enderecos_vem_do_geocodificador() -> None:
    assert not any("CNEFE" in f.url or f.nome == "cnefe" for f in QUATRO)


def test_cada_estado_tem_setores_e_dados_da_cidade() -> None:
    por_estado = {(f.nome, f.uf): f for f in QUATRO if f.uf}
    assert set(por_estado) == {
        (nome, uf)
        for uf in ("RS", "SP", "MG", "SC")
        for nome in ("setores", "crescimento", "ocasional")
    }
    sp = por_estado[("setores", "SP")]
    assert sp.arquivo == "SP_setores_CD2022.gpkg"
    assert sp.url.endswith("/gpkg/UF/SP/SP_setores_CD2022.gpkg")
    assert sp.reserva is not None and sp.reserva.arquivo == "35census_tract_2022.gpkg"
    crescimento = por_estado[("crescimento", "MG")]
    assert crescimento.arquivo == "ibge_4709_crescimento_MG.json"
    assert "localidades=N3[31]|N6[N3[31]]" in crescimento.url
    assert "N6[N3[42]]" in por_estado[("ocasional", "SC")].url


def test_osm_por_regiao_sem_repetir_e_enchente_so_com_o_rs() -> None:
    osm = [f.arquivo for f in QUATRO if f.nome == "osm"]
    assert osm == ["sul-latest.osm.pbf", "sudeste-latest.osm.pbf"]
    assert any(f.nome == "enchente" for f in QUATRO)
    sem_rs = fontes_para(["SP"])
    assert [f.arquivo for f in sem_rs if f.nome == "osm"] == ["sudeste-latest.osm.pbf"]
    assert not any(f.nome == "enchente" for f in sem_rs)


def test_estado_desconhecido_e_erro() -> None:
    with pytest.raises(ValueError, match="XX"):
        fontes_para(["XX"])


COPIA = CopiaMapa("https://copia.test/cnefe.parquet", "cnefe_ipea.parquet")
CNEFE = FonteMapa("cnefe", "https://ibge.test/43_RS.zip", "43_RS.zip", None, COPIA)
SETORES = FonteMapa(
    "setores",
    "https://ibge.test/setores.gpkg",
    "setores.gpkg",
    None,
    CopiaMapa("https://copia.test/setores.gpkg", "setores_ipea.gpkg"),
)
FAVELAS_COPIA = CopiaMapa("https://copia.test/favelas.parquet", "favelas_ipea.parquet")
FAVELAS = FonteMapa("favelas", "https://ibge.test/f.zip", "f.zip", None, FAVELAS_COPIA)
NAO_SETORIZADAS = FonteMapa(
    "favelas_nao_setorizadas", "https://ibge.test/n.zip", "n.zip", None, FAVELAS_COPIA
)
RENDA_CIDADES = FonteMapa(
    "renda_municipios",
    "https://ibge.test/municipios.zip",
    "municipios.zip",
    None,
    sem_copia="a carga calcula pelos setores",
)


def ibge_fora(pedidos: list[httpx.Request], status_ibge: int | None = None) -> httpx.MockTransport:
    """O IBGE não conecta (ou responde `status_ibge`); a cópia responde."""

    def responder(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        if pedido.url.host == "ibge.test":
            if status_ibge is None:
                raise httpx.ConnectTimeout("sem resposta", request=pedido)
            return httpx.Response(status_ibge)
        return httpx.Response(200, content=b"copia")

    return httpx.MockTransport(responder)


def resumo(
    resultado: list[tuple[FonteMapa, StatusDownloadMapa, str | None]],
) -> list[tuple[str, StatusDownloadMapa]]:
    return [(f.nome, s) for f, s, _ in resultado]


def test_ibge_fora_baixa_a_copia_e_nao_insiste_no_mesmo_servidor(tmp_path: Path) -> None:
    pedidos: list[httpx.Request] = []
    resultado = baixar_fontes(
        cliente(ibge_fora(pedidos)), tmp_path, AGORA, [CNEFE, SETORES], 5, Pausas()
    )
    assert resumo(resultado) == [
        ("cnefe", StatusDownloadMapa.COPIA),
        ("setores", StatusDownloadMapa.COPIA),
    ]
    assert (tmp_path / "cnefe_ipea.parquet").read_bytes() == b"copia"
    assert (tmp_path / "setores_ipea.gpkg").exists()
    assert not (tmp_path / "43_RS.zip").exists()
    assert [str(p.url) for p in pedidos] == [
        "https://ibge.test/43_RS.zip",
        "https://copia.test/cnefe.parquet",
        "https://copia.test/setores.gpkg",
    ]
    assert "IBGE" in (resultado[1][2] or "")
    assert not falhou(resultado)


def test_erro_http_do_ibge_nao_derruba_o_servidor(tmp_path: Path) -> None:
    pedidos: list[httpx.Request] = []
    resultado = baixar_fontes(
        cliente(ibge_fora(pedidos, 404)), tmp_path, AGORA, [CNEFE, SETORES], 5, Pausas()
    )
    assert resumo(resultado) == [
        ("cnefe", StatusDownloadMapa.COPIA),
        ("setores", StatusDownloadMapa.COPIA),
    ]
    assert "https://ibge.test/setores.gpkg" in [str(p.url) for p in pedidos]


def test_com_a_copia_na_pasta_tenta_o_ibge_de_novo(tmp_path: Path) -> None:
    (tmp_path / "cnefe_ipea.parquet").write_bytes(b"copia antiga")
    pedidos: list[httpx.Request] = []
    resultado = baixar_fontes(cliente(ibge_fora(pedidos)), tmp_path, AGORA, [CNEFE], 5, Pausas())
    assert resumo(resultado) == [("cnefe", StatusDownloadMapa.CONTINUA_COPIA)]
    assert [str(p.url) for p in pedidos] == ["https://ibge.test/43_RS.zip"]
    assert (tmp_path / "cnefe_ipea.parquet").read_bytes() == b"copia antiga"


def test_ibge_de_volta_troca_a_copia_pelo_original(tmp_path: Path) -> None:
    (tmp_path / "cnefe_ipea.parquet").write_bytes(b"copia")
    resultado = baixar_fontes(cliente(ok()), tmp_path, AGORA, [CNEFE], 5, Pausas())
    assert resumo(resultado) == [("cnefe", StatusDownloadMapa.BAIXADO)]
    assert (tmp_path / "43_RS.zip").read_bytes() == b"conteudo novo"
    assert not (tmp_path / "cnefe_ipea.parquet").exists()


def test_copia_dividida_so_some_quando_todos_os_originais_voltam(tmp_path: Path) -> None:
    (tmp_path / "favelas_ipea.parquet").write_bytes(b"copia")

    def so_favelas(pedido: httpx.Request) -> httpx.Response:
        if pedido.url.path == "/f.zip":
            return httpx.Response(200, content=b"original")
        raise httpx.ConnectError("sem resposta", request=pedido)

    fontes = [FAVELAS, NAO_SETORIZADAS]
    resultado = baixar_fontes(
        cliente(httpx.MockTransport(so_favelas)), tmp_path, AGORA, fontes, 5, Pausas()
    )
    assert resumo(resultado) == [
        ("favelas", StatusDownloadMapa.BAIXADO),
        ("favelas_nao_setorizadas", StatusDownloadMapa.CONTINUA_COPIA),
    ]
    assert (tmp_path / "favelas_ipea.parquet").exists()
    resultado = baixar_fontes(cliente(ok()), tmp_path, AGORA, fontes, 5, Pausas())
    assert resumo(resultado) == [
        ("favelas", StatusDownloadMapa.JA_TINHA),
        ("favelas_nao_setorizadas", StatusDownloadMapa.BAIXADO),
    ]
    assert not (tmp_path / "favelas_ipea.parquet").exists()


def test_original_ja_baixado_apaga_a_copia_que_sobrou(tmp_path: Path) -> None:
    (tmp_path / "43_RS.zip").write_bytes(b"original")
    (tmp_path / "cnefe_ipea.parquet").write_bytes(b"copia")
    resultado = baixar_fontes(cliente(ok()), tmp_path, AGORA, [CNEFE], 5, Pausas())
    assert resumo(resultado) == [("cnefe", StatusDownloadMapa.JA_TINHA)]
    assert not (tmp_path / "cnefe_ipea.parquet").exists()


def test_sem_copia_avisa_e_nao_conta_como_falha(tmp_path: Path) -> None:
    pedidos: list[httpx.Request] = []
    resultado = baixar_fontes(
        cliente(ibge_fora(pedidos)), tmp_path, AGORA, [RENDA_CIDADES], 5, Pausas()
    )
    assert resumo(resultado) == [("renda_municipios", StatusDownloadMapa.SEM_COPIA)]
    assert resultado[0][2] == "a carga calcula pelos setores"
    assert not falhou(resultado)


def test_copia_que_tambem_falha_e_erro(tmp_path: Path) -> None:
    tudo_fora = httpx.MockTransport(lambda r: httpx.Response(503))
    resultado = baixar_fontes(cliente(tudo_fora), tmp_path, AGORA, [CNEFE], 5, Pausas())
    assert resumo(resultado) == [("cnefe", StatusDownloadMapa.ERRO)]
    assert "503" in (resultado[0][2] or "")
    assert falhou(resultado)


def test_fontes_do_ibge_tem_copia_ou_dizem_o_que_acontece_sem_ela() -> None:
    do_ibge = [f for f in QUATRO if "ftp.ibge.gov.br" in f.url]
    assert {f.nome for f in do_ibge} == {
        "renda_setores",
        "renda_municipios",
        "dicionario_renda",
        "setores",
        "favelas",
        "favelas_nao_setorizadas",
    }
    assert all((f.reserva is None) != (f.sem_copia is None) for f in do_ibge)
    assert all(f.reserva.url.startswith("https://github.com/") for f in do_ibge if f.reserva)


def test_erro_de_conexao_em_varias_linhas_vira_uma(tmp_path: Path) -> None:
    def responder(pedido: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "uma tentativa falhou\nporque o host\n não respondeu", request=pedido
        )

    falha = httpx.MockTransport(responder)
    resultado = baixar_fontes(cliente(falha), tmp_path, AGORA, [FIXA], 5, Pausas())
    assert resultado[0][2] == "uma tentativa falhou porque o host não respondeu"
