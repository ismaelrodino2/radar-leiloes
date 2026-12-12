from pathlib import Path

import httpx
import pytest

from radar.adapters.download_caixa import (
    URL_CSV_RS,
    USER_AGENT,
    ErroDownload,
    baixar_csv_caixa,
    criar_cliente,
)


def _cliente(handler: httpx.MockTransport) -> httpx.Client:
    return criar_cliente(transport=handler)


def test_grava_o_csv_e_cria_pastas(tmp_path: Path) -> None:
    cliente = _cliente(httpx.MockTransport(lambda r: httpx.Response(200, content=b"Lista;...")))
    destino = tmp_path / "caixa" / "Lista_imoveis_RS.csv"

    resultado = baixar_csv_caixa(cliente, destino)

    assert resultado == destino
    assert destino.read_bytes() == b"Lista;..."
    assert not destino.with_suffix(".csv.tmp").exists()


def test_envia_user_agent_identificavel(tmp_path: Path) -> None:
    vistas: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        vistas.append(request)
        return httpx.Response(200, content=b"Lista;...")

    baixar_csv_caixa(_cliente(httpx.MockTransport(handler)), tmp_path / "a.csv")

    assert vistas[0].headers["User-Agent"] == USER_AGENT
    assert str(vistas[0].url) == URL_CSV_RS


def test_status_de_erro_mantem_arquivo_anterior(tmp_path: Path) -> None:
    destino = tmp_path / "a.csv"
    destino.write_bytes(b"antigo")
    cliente = _cliente(httpx.MockTransport(lambda r: httpx.Response(500)))

    with pytest.raises(ErroDownload, match="500"):
        baixar_csv_caixa(cliente, destino)

    assert destino.read_bytes() == b"antigo"


def test_pagina_html_no_lugar_do_csv(tmp_path: Path) -> None:
    destino = tmp_path / "a.csv"
    destino.write_bytes(b"antigo")
    corpo = b"  <html>Confirme que voce e humano</html>"
    cliente = _cliente(httpx.MockTransport(lambda r: httpx.Response(200, content=corpo)))

    with pytest.raises(ErroDownload, match="página"):
        baixar_csv_caixa(cliente, destino)

    assert destino.read_bytes() == b"antigo"
    assert not destino.with_suffix(".csv.tmp").exists()


def test_redirecionamento_e_erro(tmp_path: Path) -> None:
    resposta = httpx.Response(302, headers={"Location": "https://outro.example/x"})
    cliente = _cliente(httpx.MockTransport(lambda r: resposta))

    with pytest.raises(ErroDownload, match="302"):
        baixar_csv_caixa(cliente, tmp_path / "a.csv")


def test_falha_de_rede(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede")

    with pytest.raises(ErroDownload, match="sem rede"):
        baixar_csv_caixa(_cliente(httpx.MockTransport(handler)), tmp_path / "a.csv")
