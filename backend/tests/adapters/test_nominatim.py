"""O adapter do Nominatim com `httpx.MockTransport`: nada sai para a rede."""

import httpx
import pytest

from radar.adapters.download_caixa import USER_AGENT
from radar.adapters.nominatim import GeocoderFalhou, Nominatim, criar_cliente_nominatim
from radar.core.geocodificacao import ResultadoGeocoder
from radar.core.localizacao import Ponto

URL = "https://nominatim.exemplo"
CASA = {
    "lat": "-30.0403255",
    "lon": "-51.2311931",
    "category": "office",
    "address": {
        "house_number": "1501",
        "road": "Avenida Inventada",
        "suburb": "Praia de Belas",
        "city": "Porto Alegre",
        "municipality": "Porto Alegre",
        "ISO3166-2-lvl4": "BR-RS",
    },
}
RUA = {
    "lat": "-30.028",
    "lon": "-51.224",
    "category": "highway",
    "address": {"road": "Rua Inventada", "town": "Xangri-lá", "ISO3166-2-lvl4": "BR-RS"},
}


class Relogio:
    def __init__(self) -> None:
        self.agora = 100.0
        self.esperas: list[float] = []

    def __call__(self) -> float:
        return self.agora

    def dormir(self, segundos: float) -> None:
        self.esperas.append(round(segundos, 3))
        self.agora += segundos


def _nominatim(
    responder: httpx.MockTransport, relogio: Relogio | None = None
) -> tuple[Nominatim, Relogio]:
    relogio = relogio or Relogio()
    cliente = criar_cliente_nominatim(responder)
    return Nominatim(cliente, URL, dormir=relogio.dormir, relogio=relogio), relogio


def test_consulta_estruturada_com_o_user_agent_do_projeto() -> None:
    pedidos: list[httpx.Request] = []

    def responder(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        return httpx.Response(200, json=[CASA])

    geocoder, _ = _nominatim(httpx.MockTransport(responder))
    resultados = geocoder.buscar(1501, "avenida inventada", "Porto Alegre", "RS")
    pedido = pedidos[0]
    assert pedido.url.path == "/search"
    assert dict(pedido.url.params) == {
        "street": "1501 avenida inventada",
        "city": "Porto Alegre",
        "state": "Rio Grande do Sul",
        "country": "Brasil",
        "format": "jsonv2",
        "addressdetails": "1",
        "limit": "5",
    }
    assert pedido.headers["User-Agent"] == USER_AGENT
    assert resultados == [
        ResultadoGeocoder(
            Ponto(-51.2311931, -30.0403255),
            False,
            "1501",
            ("porto alegre",),
            "RS",
            ("praia de belas",),
        )
    ]


def test_sem_numero_manda_so_a_rua_e_le_a_rua() -> None:
    pedidos: list[httpx.Request] = []

    def responder(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        return httpx.Response(200, json=[RUA])

    geocoder, _ = _nominatim(httpx.MockTransport(responder))
    [resultado] = geocoder.buscar(None, "rua inventada", "Xangri-lá", "RS")
    assert pedidos[0].url.params["street"] == "rua inventada"
    assert resultado.rua
    assert resultado.cidades == ("xangri la",)
    assert resultado.numero_casa is None


def test_espera_mais_de_um_segundo_entre_consultas() -> None:
    geocoder, relogio = _nominatim(httpx.MockTransport(lambda _: httpx.Response(200, json=[])))
    geocoder.buscar(1, "rua a", "Cidade", "RS")
    relogio.agora += 0.3
    geocoder.buscar(2, "rua a", "Cidade", "RS")
    geocoder.buscar(3, "rua a", "Cidade", "RS")
    assert relogio.esperas == [0.8, 1.1]


@pytest.mark.parametrize("status", [403, 429, 500])
def test_status_diferente_de_200_falha(status: int) -> None:
    geocoder, _ = _nominatim(httpx.MockTransport(lambda _: httpx.Response(status)))
    with pytest.raises(GeocoderFalhou, match=str(status)):
        geocoder.buscar(1, "rua a", "Cidade", "RS")


def test_rede_fora_falha() -> None:
    def responder(pedido: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede", request=pedido)

    geocoder, _ = _nominatim(httpx.MockTransport(responder))
    with pytest.raises(GeocoderFalhou, match="sem rede"):
        geocoder.buscar(1, "rua a", "Cidade", "RS")


def test_resposta_que_nao_e_lista_falha() -> None:
    geocoder, _ = _nominatim(httpx.MockTransport(lambda _: httpx.Response(200, json={"x": 1})))
    with pytest.raises(GeocoderFalhou):
        geocoder.buscar(1, "rua a", "Cidade", "RS")
