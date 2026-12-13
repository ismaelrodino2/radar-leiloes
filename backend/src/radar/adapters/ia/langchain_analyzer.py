from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import urlsplit

import httpx
from langchain.chat_models import init_chat_model
from langchain_core.exceptions import OutputParserException
from pydantic import BaseModel, ValidationError

from radar.adapters.ia.prompts import PROMPT_EDITAL, PROMPT_MATRICULA, VERSAO_PROMPT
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
# O padrão do Ollama (2048 tokens) cortaria em silêncio o texto de uma matrícula longa.
OLLAMA_NUM_CTX_PADRAO = 16384


class _EsquemaOnus(BaseModel):
    tipo: TipoOnus
    ato: str | None = None
    cancelado: bool
    trecho: str
    trecho_cancelamento: str | None = None


class _EsquemaMatricula(BaseModel):
    onus: list[_EsquemaOnus]
    fracao_ideal: bool | None = None
    trecho_fracao: str | None = None
    data_certidao: date | None = None


class _EsquemaEdital(BaseModel):
    ocupacao: Ocupacao | None = None
    trecho: str | None = None


@dataclass(frozen=True)
class _TextoEnviado:
    """O que o modelo recebeu: se o texto foi anonimizado e quantos caracteres tinha."""

    anonimizado: bool
    tamanho: int


def separar_modelo(texto: str) -> tuple[str, str]:
    """`ollama:qwen3:8b` vira `("ollama", "qwen3:8b")`: o provedor vem antes do primeiro `:`."""
    provedor, separador, nome = texto.partition(":")
    if not separador or not provedor or not nome:
        raise AnaliseFalhou("use o formato provedor:modelo, ex.: ollama:qwen3:8b")
    return provedor, nome


def ollama_e_local(url: str) -> bool:
    """O Ollama só conta como local se o endereço é da própria máquina."""
    try:
        host = urlsplit(url if "://" in url else f"//{url}").hostname
    except ValueError:
        return False
    return host in ("127.0.0.1", "::1", "localhost")


def _resumo_do_erro(erro: Exception) -> str:
    """Só o tipo do erro e o começo da primeira linha, sem trazer texto do documento."""
    linhas = str(erro).strip().splitlines()
    primeira = anonimizar(linhas[0][:200]).texto if linhas else ""
    return f"{type(erro).__name__}: {primeira}" if primeira else type(erro).__name__


def _criar_modelo_padrao(ollama_url: str, num_ctx: int) -> Callable[[str, str], Any]:
    def criar(provedor: str, nome: str) -> Any:
        if provedor == "ollama":
            # base_url sempre explícito (OLLAMA_HOST é ignorado) e sem proxy do ambiente.
            return init_chat_model(
                nome,
                model_provider=provedor,
                base_url=ollama_url,
                num_ctx=num_ctx,
                client_kwargs={"trust_env": False},
            )
        return init_chat_model(nome, model_provider=provedor)

    return criar


class LangChainAnalyzer:
    def __init__(
        self,
        modelo: str,
        permite_externo: bool,
        criar_modelo: Callable[[str, str], Any] | None = None,
        ollama_url: str = OLLAMA_URL_PADRAO,
        ollama_num_ctx: int = OLLAMA_NUM_CTX_PADRAO,
    ) -> None:
        self._modelo = modelo
        self._permite_externo = permite_externo
        self._ollama_url = ollama_url
        self._criar_modelo = criar_modelo or _criar_modelo_padrao(ollama_url, ollama_num_ctx)

    def analisar_matricula(self, texto: str) -> AnaliseMatricula:
        resposta, enviado = self._invocar(PROMPT_MATRICULA, texto, _EsquemaMatricula)
        return AnaliseMatricula(
            onus=tuple(
                Onus(o.tipo, o.ato, o.cancelado, o.trecho, o.trecho_cancelamento)
                for o in resposta.onus
            ),
            fracao_ideal=resposta.fracao_ideal,
            data_certidao=resposta.data_certidao,
            modelo=self._modelo,
            trecho_fracao=resposta.trecho_fracao,
            anonimizado=enviado.anonimizado,
            versao_prompt=VERSAO_PROMPT,
            tamanho_texto=enviado.tamanho,
        )

    def analisar_edital(self, texto: str, numero: str, endereco: str) -> AnaliseEdital:
        prompt = PROMPT_EDITAL.format(numero=numero, endereco=endereco)
        resposta, enviado = self._invocar(prompt, texto, _EsquemaEdital)
        return AnaliseEdital(
            resposta.ocupacao,
            resposta.trecho,
            self._modelo,
            anonimizado=enviado.anonimizado,
            versao_prompt=VERSAO_PROMPT,
            tamanho_texto=enviado.tamanho,
        )

    @property
    def modelo(self) -> str:
        return self._modelo

    def conferir(self) -> None:
        """Recusa, sem chamar o modelo, a configuração que mandaria texto para fora sem licença."""
        self._destino()

    def _destino(self) -> tuple[str, str, bool]:
        """Provedor, nome do modelo e se o texto sai da máquina (só com licença)."""
        provedor, nome = separar_modelo(self._modelo)
        if provedor == "ollama" and not ollama_e_local(self._ollama_url):
            externo = True
            aviso = "o RADAR_OLLAMA_URL não é desta máquina"
        else:
            externo = provedor != "ollama"
            aviso = "modelo externo"
        if externo and not self._permite_externo:
            raise AnaliseFalhou(
                f"{aviso} bloqueado: ligue RADAR_IA_PERMITE_EXTERNO e o texto será anonimizado"
            )
        return provedor, nome, externo

    def _invocar[T: BaseModel](
        self, prompt: str, texto: str, esquema: type[T]
    ) -> tuple[T, _TextoEnviado]:
        provedor, nome, externo = self._destino()
        if externo:
            texto = anonimizar(texto).texto
        enviado = _TextoEnviado(anonimizado=externo, tamanho=len(texto))
        try:
            modelo = self._criar_modelo(provedor, nome).with_structured_output(esquema)
            resposta = modelo.invoke([("system", prompt), ("human", texto)])
        except (ValidationError, OutputParserException) as erro:
            raise AnaliseFalhou("resposta do modelo fora do formato esperado") from erro
        except (httpx.ConnectError, ConnectionError) as erro:
            if provedor == "ollama":
                raise AnaliseFalhou("Ollama fora do ar: rode `ollama serve`") from erro
            raise AnaliseFalhou(f"falha de conexão com o provedor {provedor}") from erro
        except Exception as erro:
            raise AnaliseFalhou(f"falha ao consultar o modelo: {_resumo_do_erro(erro)}") from erro
        if not isinstance(resposta, esquema):
            raise AnaliseFalhou("resposta do modelo fora do formato esperado")
        return resposta, enviado
