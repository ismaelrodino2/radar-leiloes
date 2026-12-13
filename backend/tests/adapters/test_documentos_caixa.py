from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from radar.adapters.documentos_caixa import LIMITE_BYTES, DocumentoIndisponivel, baixar_pdf
from radar.adapters.download_caixa import ErroDownload, criar_cliente

URL = "https://venda-imoveis.caixa.gov.br/editais/matricula/RS/0000000000001.pdf"
PDF = b"%PDF-1.4\n%fake\n"


def _cliente(status: int, conteudo: bytes, headers: dict[str, str] | None = None) -> httpx.Client:
    transporte = httpx.MockTransport(
        lambda r: httpx.Response(status, content=conteudo, headers=headers)
    )
    return criar_cliente(transport=transporte)


def test_grava_pdf(tmp_path: Path) -> None:
    destino = tmp_path / "m" / "1.pdf"
    assert baixar_pdf(_cliente(200, PDF), URL, destino) == len(PDF)
    assert destino.read_bytes() == PDF
    assert not list(destino.parent.glob("*.tmp"))


def test_404_e_indisponivel(tmp_path: Path) -> None:
    destino = tmp_path / "1.pdf"
    with pytest.raises(DocumentoIndisponivel):
        baixar_pdf(_cliente(404, b""), URL, destino)
    assert list(tmp_path.iterdir()) == []


def test_html_com_200_nao_grava(tmp_path: Path) -> None:
    destino = tmp_path / "1.pdf"
    with pytest.raises(ErroDownload) as erro:
        baixar_pdf(_cliente(200, b"<html>erro</html>"), URL, destino)
    assert erro.value.status_http == 200
    assert not destino.exists()


def test_redirecionamento_guarda_status(tmp_path: Path) -> None:
    with pytest.raises(ErroDownload) as erro:
        baixar_pdf(_cliente(302, b""), URL, tmp_path / "1.pdf")
    assert erro.value.status_http == 302


def test_status_500_guarda_status(tmp_path: Path) -> None:
    with pytest.raises(ErroDownload) as erro:
        baixar_pdf(_cliente(500, b""), URL, tmp_path / "1.pdf")
    assert erro.value.status_http == 500


def test_content_length_acima_do_limite_nao_grava(tmp_path: Path) -> None:
    destino = tmp_path / "1.pdf"
    cliente = _cliente(200, PDF, {"Content-Length": str(LIMITE_BYTES + 1)})
    with pytest.raises(ErroDownload, match="30 MB"):
        baixar_pdf(cliente, URL, destino)
    assert not destino.exists()


def test_corpo_acima_do_limite_nao_grava(tmp_path: Path) -> None:
    destino = tmp_path / "1.pdf"

    def pedacos() -> Iterator[bytes]:
        yield b"%PDF"
        yield b"0" * LIMITE_BYTES

    def responder(requisicao: httpx.Request) -> httpx.Response:
        resposta = httpx.Response(200, content=pedacos())
        assert "Content-Length" not in resposta.headers
        return resposta

    with pytest.raises(ErroDownload, match="30 MB"):
        baixar_pdf(criar_cliente(transport=httpx.MockTransport(responder)), URL, destino)
    assert list(tmp_path.iterdir()) == []


def test_falha_de_rede_vira_erro_sem_status(tmp_path: Path) -> None:
    def falhar(requisicao: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede")

    cliente = criar_cliente(transport=httpx.MockTransport(falhar))
    with pytest.raises(ErroDownload) as erro:
        baixar_pdf(cliente, URL, tmp_path / "1.pdf")
    assert erro.value.status_http is None
