import httpx
import pytest

from radar.adapters.download_caixa import criar_cliente
from radar.adapters.mega.cliente import BloqueioMega, ErroMega, baixar_pagina, url_da_lista

URL = "https://www.megaleiloes.com.br/imoveis/casas/rs/x/y-x1"


def _baixar(resposta: httpx.Response | Exception, url: str = URL) -> str:
    def responder(pedido: httpx.Request) -> httpx.Response:
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    with criar_cliente(transport=httpx.MockTransport(responder)) as cliente:
        return baixar_pagina(cliente, url)


def test_devolve_a_pagina() -> None:
    assert _baixar(httpx.Response(200, text="<p>olá</p>")) == "<p>olá</p>"


@pytest.mark.parametrize("status", [301, 302, 403, 429])
def test_bloqueio(status: int) -> None:
    with pytest.raises(BloqueioMega) as erro:
        _baixar(httpx.Response(status))
    assert erro.value.status_http == status


@pytest.mark.parametrize("resposta", [httpx.Response(500), httpx.ConnectTimeout("x")])
def test_erro_comum_nao_e_bloqueio(resposta: httpx.Response | Exception) -> None:
    with pytest.raises(ErroMega) as erro:
        _baixar(resposta)
    assert not isinstance(erro.value, BloqueioMega)


def test_so_acessa_o_site_do_mega() -> None:
    with pytest.raises(ValueError):
        _baixar(httpx.Response(200), "https://outro-site.example/imoveis/1")


def test_paginas_da_lista() -> None:
    assert url_da_lista(1) == "https://www.megaleiloes.com.br/vendedores/santander"
    assert url_da_lista(3) == "https://www.megaleiloes.com.br/vendedores/santander?pagina=3"
