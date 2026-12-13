"""Envio opcional da avaliação ao LangSmith: só o dataset (texto anonimizado e rótulo) e as
métricas. O tracing nunca é ligado aqui."""

from collections.abc import Callable, Sequence
from typing import Any

from langsmith import Client
from pydantic import SecretStr

from radar.core.anonimizar import contem_dado_pessoal
from radar.core.avaliacao_ia import MetricasModelo, Rotulo


def _texto(valor: object) -> str | None:
    return None if valor is None else str(valor)


def _metricas(m: MetricasModelo) -> dict[str, Any]:
    return {
        "modelo": m.modelo,
        "documentos": m.documentos,
        "erros": m.erros,
        "precisao_onus": _texto(m.precisao_onus),
        "revocacao_onus": _texto(m.revocacao_onus),
        "acerto_fracao": _texto(m.acerto_fracao),
        "acerto_data": _texto(m.acerto_data),
        "tempo_medio_s": _texto(m.tempo_medio_s),
        "custo_total_usd": _texto(m.custo_total_usd),
        "escaladas": m.escaladas,
    }


def _exemplo(texto: str, rotulo: Rotulo) -> dict[str, Any]:
    # O nome do arquivo fica de fora: só o texto anonimizado e o rótulo saem da máquina.
    return {
        "inputs": {"texto": texto},
        "reference_outputs": {
            "onus": [
                {"tipo": tipo.value, "cancelado": cancelado}
                for tipo, cancelado in sorted(rotulo.onus, key=lambda o: (o[0].value, o[1]))
            ],
            "fracao_ideal": rotulo.fracao_ideal,
            "data_certidao": rotulo.data_certidao.isoformat() if rotulo.data_certidao else None,
        },
    }


def enviar_avaliacao(
    nome: str,
    entradas: Sequence[tuple[str, Rotulo]],
    metricas: Sequence[MetricasModelo],
    cliente: Any | None = None,
    api_key: SecretStr | None = None,
    avisar: Callable[[str], None] | None = None,
) -> str | None:
    """Cria o dataset no LangSmith, com as métricas nos metadados, e devolve a URL dele.

    Devolve `None` se o LangSmith estiver indisponível (sem chave, sem internet, erro do
    serviço): a avaliação local não depende dele. A chave é passada ao cliente de forma
    explícita e nunca aparece em mensagem. Entrada cujo texto ainda tem CPF ou CNPJ não vai.
    """
    aviso = avisar or (lambda _mensagem: None)
    try:
        if cliente is None:
            if api_key is None:
                return None
            cliente = Client(api_key=api_key.get_secret_value())
        exemplos = []
        for numero, (texto, rotulo) in enumerate(entradas, start=1):
            if contem_dado_pessoal(texto):
                aviso(f"documento {numero} não foi enviado ao LangSmith: ainda tem dado pessoal")
                continue
            exemplos.append(_exemplo(texto, rotulo))
        dataset = cliente.create_dataset(
            nome,
            description="Matrículas anonimizadas com rótulos feitos à mão (radar-leiloes).",
            metadata={"metricas": [_metricas(m) for m in metricas]},
        )
        if exemplos:
            cliente.create_examples(dataset_id=dataset.id, examples=exemplos)
        return str(dataset.url)
    except Exception:  # noqa: BLE001 - qualquer falha do serviço vira "indisponível"
        return None
