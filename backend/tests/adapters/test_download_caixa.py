from pathlib import Path

import httpx
import pytest

from radar.adapters.download_caixa import (
    USER_AGENT,
    ErroDownload,
    baixar_csv_caixa,
    criar_cliente,
    url_csv,
)
from tests.fabricas import LINHA_OK, montar_csv

CSV_BOM = montar_csv(LINHA_OK)


def _cliente(handler: httpx.MockTransport) -> httpx.Client:
    return criar_cliente(transport=handler)


def test_grava_o_csv_e_cria_pastas(tmp_path: Path) -> None:
    cliente = _cliente(httpx.MockTransport(lambda r: httpx.Response(200, content=CSV_BOM)))
    destino = tmp_path / "caixa" / "Lista_imoveis_RS.csv"

    resultado = baixar_csv_caixa(cliente, destino, url_csv("RS"))

    assert resultado == destino
    assert destino.read_bytes() == CSV_BOM
    assert not destino.with_suffix(".csv.tmp").exists()


def test_envia_user_agent_identificavel(tmp_path: Path) -> None:
    vistas: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        vistas.append(request)
        return httpx.Response(200, content=CSV_BOM)

    baixar_csv_caixa(_cliente(httpx.MockTransport(handler)), tmp_path / "a.csv", url_csv("RS"))

    assert vistas[0].headers["User-Agent"] == USER_AGENT
    assert str(vistas[0].url) == url_csv("RS")


def test_status_de_erro_mantem_arquivo_anterior(tmp_path: Path) -> None:
    destino = tmp_path / "a.csv"
    destino.write_bytes(b"antigo")
    cliente = _cliente(httpx.MockTransport(lambda r: httpx.Response(500)))

    with pytest.raises(ErroDownload, match="500"):
        baixar_csv_caixa(cliente, destino, url_csv("RS"))

    assert destino.read_bytes() == b"antigo"


def test_pagina_html_no_lugar_do_csv(tmp_path: Path) -> None:
    destino = tmp_path / "a.csv"
    destino.write_bytes(b"antigo")
    corpo = b"  <html>Confirme que voce e humano</html>"
    cliente = _cliente(httpx.MockTransport(lambda r: httpx.Response(200, content=corpo)))

    with pytest.raises(ErroDownload, match="página"):
        baixar_csv_caixa(cliente, destino, url_csv("RS"))

    assert destino.read_bytes() == b"antigo"
    assert not destino.with_suffix(".csv.tmp").exists()


def test_redirecionamento_e_erro(tmp_path: Path) -> None:
    resposta = httpx.Response(302, headers={"Location": "https://outro.example/x"})
    cliente = _cliente(httpx.MockTransport(lambda r: resposta))

    with pytest.raises(ErroDownload, match="302") as info:
        baixar_csv_caixa(cliente, tmp_path / "a.csv", url_csv("RS"))
    assert "--arquivo" in str(info.value)


def test_falha_de_rede(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede")

    with pytest.raises(ErroDownload, match="sem rede"):
        baixar_csv_caixa(_cliente(httpx.MockTransport(handler)), tmp_path / "a.csv", url_csv("RS"))


@pytest.mark.parametrize("corpo", [b"", b"  \r\n ", b"Service Unavailable"])
def test_corpo_que_nao_e_o_csv_mantem_arquivo_anterior(tmp_path: Path, corpo: bytes) -> None:
    destino = tmp_path / "a.csv"
    destino.write_bytes(b"antigo")
    cliente = _cliente(httpx.MockTransport(lambda r: httpx.Response(200, content=corpo)))

    with pytest.raises(ErroDownload):
        baixar_csv_caixa(cliente, destino, url_csv("RS"))

    assert destino.read_bytes() == b"antigo"
    assert not destino.with_suffix(".csv.tmp").exists()


@pytest.mark.parametrize(
    ("resposta", "status"),
    [
        (httpx.Response(302, headers={"Location": "/x"}), 302),
        (httpx.Response(500), 500),
        (httpx.Response(200, content=b"<html>humano?</html>"), 200),
        (httpx.Response(200, content=b"lixo"), 200),
    ],
)
def test_erro_guarda_o_status_http(tmp_path: Path, resposta: httpx.Response, status: int) -> None:
    cliente = _cliente(httpx.MockTransport(lambda r: resposta))
    with pytest.raises(ErroDownload) as erro:
        baixar_csv_caixa(cliente, tmp_path / "a.csv", url_csv("RS"))
    assert erro.value.status_http == status


def test_erro_de_rede_nao_tem_status(tmp_path: Path) -> None:
    def falha(requisicao: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede")

    with pytest.raises(ErroDownload) as erro:
        baixar_csv_caixa(_cliente(httpx.MockTransport(falha)), tmp_path / "a.csv", url_csv("RS"))
    assert erro.value.status_http is None


def test_url_csv() -> None:
    assert url_csv("SP").endswith("/listaweb/Lista_imoveis_SP.csv")
    assert url_csv("RS") != url_csv("SP")
