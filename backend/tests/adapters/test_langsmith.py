from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import SecretStr

from radar.adapters.ia import langsmith
from radar.adapters.ia.langsmith import enviar_avaliacao
from radar.core.analise import TipoOnus
from radar.core.avaliacao_ia import MetricasModelo, Rotulo

ROTULO = Rotulo("a.pdf", ((TipoOnus.PENHORA, False),), False, date(2026, 8, 28))
METRICAS = MetricasModelo(
    "ollama:qwen3:8b",
    2,
    0,
    Decimal("1.00"),
    Decimal("0.50"),
    None,
    Decimal("1.00"),
    Decimal("3.20"),
    Decimal("0.0042"),
    0,
)


class Cliente:
    def __init__(self) -> None:
        self.datasets: list[tuple[str, dict[str, Any]]] = []
        self.exemplos: list[Any] = []

    def create_dataset(self, nome: str, **k: Any) -> Any:
        self.datasets.append((nome, k))
        return type("D", (), {"id": "1", "url": "https://smith.exemplo/x"})()

    def create_examples(self, **k: Any) -> None:
        self.exemplos.extend(k["examples"])


def test_langsmith_indisponivel_devolve_none() -> None:
    class ClienteQuebrado:
        def create_dataset(self, *a: Any, **k: Any) -> Any:
            raise ConnectionError("sem internet")

    assert enviar_avaliacao("radar", [], [], cliente=ClienteQuebrado()) is None


def test_langsmith_nao_envia_entrada_com_cpf() -> None:
    cliente = Cliente()
    avisos: list[str] = []
    enviar_avaliacao(
        "radar",
        [("CPF 000.000.000-00", ROTULO)],
        [],
        cliente=cliente,
        avisar=avisos.append,
    )
    assert cliente.exemplos == []
    # O aviso é só local: nomeia o arquivo do rótulo, nunca o número.
    assert avisos and "a.pdf" in avisos[0] and "000.000" not in avisos[0]


def test_envia_texto_rotulo_e_metricas_e_devolve_a_url() -> None:
    cliente = Cliente()
    url = enviar_avaliacao("radar-teste", [("R-4 PENHORA", ROTULO)], [METRICAS], cliente=cliente)
    assert url == "https://smith.exemplo/x"
    nome, extras = cliente.datasets[0]
    assert nome == "radar-teste"
    assert extras["metadata"]["metricas"][0]["modelo"] == "ollama:qwen3:8b"
    assert extras["metadata"]["metricas"][0]["revocacao_onus"] == "0.50"
    assert extras["metadata"]["metricas"][0]["acerto_fracao"] is None
    assert cliente.exemplos == [
        {
            "inputs": {"texto": "R-4 PENHORA"},
            "reference_outputs": {
                "onus": [{"tipo": "penhora", "cancelado": False}],
                "fracao_ideal": False,
                "data_certidao": "2026-08-28",
            },
        }
    ]


def test_sem_chave_nem_cliente_nao_envia() -> None:
    assert enviar_avaliacao("radar", [("R-4", ROTULO)], [METRICAS]) is None


def test_a_chave_vai_explicita_para_o_cliente(monkeypatch: Any) -> None:
    criados: list[dict[str, Any]] = []

    class ClienteFalso(Cliente):
        def __init__(self, **k: Any) -> None:
            super().__init__()
            criados.append(k)

    monkeypatch.setattr(langsmith, "Client", ClienteFalso)
    url = enviar_avaliacao("radar", [("R-4", ROTULO)], [], api_key=SecretStr("chave-ls"))
    assert url == "https://smith.exemplo/x"
    assert criados == [{"api_key": "chave-ls"}]


def test_erro_ao_criar_o_cliente_nao_vaza_a_chave(monkeypatch: Any) -> None:
    def quebra(**k: Any) -> Any:
        raise RuntimeError(f"falhou com {k['api_key']}")

    monkeypatch.setattr(langsmith, "Client", quebra)
    assert enviar_avaliacao("radar", [], [], api_key=SecretStr("chave-ls")) is None


def test_onus_repetidos_vao_repetidos_no_exemplo() -> None:
    cliente = Cliente()
    duas = Rotulo("a.pdf", ((TipoOnus.PENHORA, False), (TipoOnus.PENHORA, False)), None, None)
    enviar_avaliacao("radar", [("R-4 PENHORA", duas)], [], cliente=cliente)
    assert cliente.exemplos[0]["reference_outputs"]["onus"] == [
        {"tipo": "penhora", "cancelado": False},
        {"tipo": "penhora", "cancelado": False},
    ]
