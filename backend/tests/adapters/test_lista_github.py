import httpx
import pytest

from radar.adapters.csv_caixa import ler_csv_caixa
from radar.adapters.download_caixa import ErroDownload, criar_cliente
from radar.adapters.lista_github import baixar_lista_github, url_lista_github
from tests.fabricas import LINHA_OK, montar_csv

CSV = montar_csv(LINHA_OK)
EM_UTF8 = CSV.decode("iso-8859-1").encode("utf-8")


def _baixar(resposta: httpx.Response | Exception) -> bytes:
    def atender(requisicao: httpx.Request) -> httpx.Response:
        assert str(requisicao.url) == url_lista_github("RS")
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    with criar_cliente(transport=httpx.MockTransport(atender)) as cliente:
        return baixar_lista_github(cliente, "RS")


def test_url_e_a_da_copia_e_nunca_a_da_caixa() -> None:
    assert url_lista_github("SC") == (
        "https://raw.githubusercontent.com/xnetinho/caixa-imoveis/master/data/SC/imoveis.csv"
    )


@pytest.mark.parametrize("prefixo", [b"", b"\xef\xbb\xbf"])
def test_acentos_ficam_como_no_arquivo_da_caixa(prefixo: bytes) -> None:
    conteudo = _baixar(httpx.Response(200, content=prefixo + EM_UTF8))
    assert conteudo == CSV
    assert ler_csv_caixa(conteudo).imoveis[0].bairro == "SÃO JOÃO"


@pytest.mark.parametrize(
    "corpo", ["preço em €".encode(), b"\xff\xfe invalido"], ids=["fora do latin-1", "nao e utf-8"]
)
def test_caractere_que_nao_converte_e_falha(corpo: bytes) -> None:
    with pytest.raises(ErroDownload, match="acentos"):
        _baixar(httpx.Response(200, content=corpo))


def test_arquivo_sumido_e_falha_com_o_status() -> None:
    with pytest.raises(ErroDownload, match="GitHub") as erro:
        _baixar(httpx.Response(404))
    assert erro.value.status_http == 404


def test_rede_fora_e_falha() -> None:
    with pytest.raises(ErroDownload, match="GitHub"):
        _baixar(httpx.ConnectError("sem rede"))
