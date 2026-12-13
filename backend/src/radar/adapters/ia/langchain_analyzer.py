from collections.abc import Callable
from datetime import date
from typing import Any

import httpx
from langchain.chat_models import init_chat_model
from pydantic import BaseModel, ValidationError

from radar.adapters.ia.prompts import PROMPT_EDITAL, PROMPT_MATRICULA
from radar.core.analise import (
    AnaliseEdital,
    AnaliseFalhou,
    AnaliseMatricula,
    Onus,
    TipoOnus,
)
from radar.core.anonimizar import anonimizar
from radar.core.anotacoes import Ocupacao

OLLAMA_URL_PADRAO = "http://127.0.0.1:11434"


class _EsquemaOnus(BaseModel):
    tipo: TipoOnus
    ato: str | None = None
    cancelado: bool
    trecho: str
    trecho_cancelamento: str | None = None


class _EsquemaMatricula(BaseModel):
    onus: list[_EsquemaOnus]
    fracao_ideal: bool | None = None
    data_certidao: date | None = None


class _EsquemaEdital(BaseModel):
    ocupacao: Ocupacao | None = None
    trecho: str | None = None


def separar_modelo(texto: str) -> tuple[str, str]:
    """`ollama:qwen3:8b` vira `("ollama", "qwen3:8b")`: o provedor vem antes do primeiro `:`."""
    provedor, _, nome = texto.partition(":")
    return provedor, nome


def _criar_modelo_padrao(ollama_url: str) -> Callable[[str, str], Any]:
    def criar(provedor: str, nome: str) -> Any:
        if provedor == "ollama":
            return init_chat_model(nome, model_provider=provedor, base_url=ollama_url)
        return init_chat_model(nome, model_provider=provedor)

    return criar


class LangChainAnalyzer:
    def __init__(
        self,
        modelo: str,
        permite_externo: bool,
        criar_modelo: Callable[[str, str], Any] | None = None,
        ollama_url: str = OLLAMA_URL_PADRAO,
    ) -> None:
        self._modelo = modelo
        self._permite_externo = permite_externo
        self._criar_modelo = criar_modelo or _criar_modelo_padrao(ollama_url)

    def analisar_matricula(self, texto: str) -> AnaliseMatricula:
        resposta = self._invocar(PROMPT_MATRICULA, texto, _EsquemaMatricula)
        return AnaliseMatricula(
            onus=tuple(
                Onus(o.tipo, o.ato, o.cancelado, o.trecho, o.trecho_cancelamento)
                for o in resposta.onus
            ),
            fracao_ideal=resposta.fracao_ideal,
            data_certidao=resposta.data_certidao,
            modelo=self._modelo,
        )

    def analisar_edital(self, texto: str) -> AnaliseEdital:
        resposta = self._invocar(PROMPT_EDITAL, texto, _EsquemaEdital)
        return AnaliseEdital(resposta.ocupacao, resposta.trecho, self._modelo)

    def _invocar[T: BaseModel](self, prompt: str, texto: str, esquema: type[T]) -> T:
        provedor, nome = separar_modelo(self._modelo)
        if provedor != "ollama":
            if not self._permite_externo:
                raise AnaliseFalhou(
                    "modelo externo bloqueado: ligue RADAR_IA_PERMITE_EXTERNO "
                    "e o texto será anonimizado"
                )
            texto = anonimizar(texto).texto
        try:
            modelo = self._criar_modelo(provedor, nome).with_structured_output(esquema)
            resposta = modelo.invoke([("system", prompt), ("human", texto)])
        except (httpx.ConnectError, ConnectionError) as erro:
            raise AnaliseFalhou("Ollama fora do ar: rode `ollama serve`") from erro
        except ValidationError as erro:
            raise AnaliseFalhou("resposta do modelo fora do formato esperado") from erro
        except Exception as erro:
            raise AnaliseFalhou(f"falha ao consultar o modelo: {erro}") from erro
        if not isinstance(resposta, esquema):
            raise AnaliseFalhou("resposta do modelo fora do formato esperado")
        return resposta
