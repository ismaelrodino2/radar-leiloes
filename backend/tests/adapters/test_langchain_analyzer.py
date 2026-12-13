from datetime import date
from typing import Any

import httpx
import pytest

from radar.adapters.ambiente import Ambiente
from radar.adapters.ia.langchain_analyzer import LangChainAnalyzer, separar_modelo
from radar.core.analise import AnaliseFalhou, AnaliseMatricula, Onus, TipoOnus
from radar.core.anotacoes import Ocupacao
from tests.ia_exemplos import EDITAL_OCUPADO, MATRICULA_COM_PENHORA


class ModeloFalso:
    def __init__(self, resposta: Any = None, erro: Exception | None = None) -> None:
        self.resposta = resposta
        self.erro = erro
        self.recebido: list[Any] = []
        self.esquema: Any = None

    def with_structured_output(self, esquema: Any) -> "ModeloFalso":
        self.esquema = esquema
        return self

    def invoke(self, mensagens: Any) -> Any:
        self.recebido.append(mensagens)
        if self.erro:
            raise self.erro
        return self.esquema.model_validate(self.resposta)


RESPOSTA = {
    "onus": [
        {
            "tipo": "penhora",
            "ato": "R-4",
            "cancelado": False,
            "trecho": "R-4 PENHORA",
            "trecho_cancelamento": None,
        }
    ],
    "fracao_ideal": False,
    "data_certidao": "2026-08-28",
}


def _analisador(
    falso: ModeloFalso, modelo: str = "ollama:qwen3:8b", externo: bool = False
) -> LangChainAnalyzer:
    return LangChainAnalyzer(modelo, externo, criar_modelo=lambda p, n: falso)


def test_separar_modelo() -> None:
    assert separar_modelo("ollama:qwen3:8b") == ("ollama", "qwen3:8b")


def test_converte_para_o_core() -> None:
    a = _analisador(ModeloFalso(RESPOSTA)).analisar_matricula(MATRICULA_COM_PENHORA)
    assert a == AnaliseMatricula(
        (Onus(TipoOnus.PENHORA, "R-4", False, "R-4 PENHORA"),),
        False,
        date(2026, 8, 28),
        "ollama:qwen3:8b",
    )


def test_ollama_recebe_texto_completo() -> None:
    falso = ModeloFalso(RESPOSTA)
    _analisador(falso).analisar_matricula(MATRICULA_COM_PENHORA)
    assert "000.000.000-00" in str(falso.recebido[0])


def test_externo_bloqueado_por_padrao() -> None:
    falso = ModeloFalso(RESPOSTA)
    analisador = _analisador(falso, "anthropic:claude-haiku-5-5", False)
    with pytest.raises(AnaliseFalhou, match="RADAR_IA_PERMITE_EXTERNO"):
        analisador.analisar_matricula("x")
    assert falso.recebido == []


def test_externo_recebe_texto_anonimizado() -> None:
    falso = ModeloFalso(RESPOSTA)
    _analisador(falso, "anthropic:claude-haiku-5-5", True).analisar_matricula(MATRICULA_COM_PENHORA)
    enviado = str(falso.recebido[0])
    assert "000.000.000-00" not in enviado and "FULANO" not in enviado


def test_resposta_fora_do_esquema() -> None:
    with pytest.raises(AnaliseFalhou, match="fora do formato"):
        _analisador(ModeloFalso({"onus": "muitos"})).analisar_matricula("x" * 600)


@pytest.mark.parametrize(
    "erro", [httpx.ConnectError("recusada"), ConnectionError("Failed to connect to Ollama")]
)
def test_ollama_fora_do_ar(erro: Exception) -> None:
    with pytest.raises(AnaliseFalhou, match="ollama serve"):
        _analisador(ModeloFalso(erro=erro)).analisar_matricula("x" * 600)


def test_outro_erro_do_modelo_vira_falha_com_mensagem() -> None:
    with pytest.raises(AnaliseFalhou, match="boom"):
        _analisador(ModeloFalso(erro=RuntimeError("boom"))).analisar_matricula("x" * 600)


def test_edital_converte_para_o_core() -> None:
    falso = ModeloFalso({"ocupacao": "ocupado", "trecho": "ocupado por terceiros"})
    a = _analisador(falso).analisar_edital(EDITAL_OCUPADO)
    assert a.ocupacao is Ocupacao.OCUPADO
    assert a.trecho == "ocupado por terceiros"
    assert a.modelo == "ollama:qwen3:8b"


def test_edital_sem_mencao() -> None:
    a = _analisador(ModeloFalso({"ocupacao": None, "trecho": None})).analisar_edital("x")
    assert a.ocupacao is None and a.trecho is None


def test_ambiente_tem_padroes_da_ia() -> None:
    amb = Ambiente(database_url="x", _env_file=None)
    assert amb.modelo_ia == "ollama:qwen3:8b"
    assert amb.ia_permite_externo is False
    assert amb.ollama_url == "http://127.0.0.1:11434"
