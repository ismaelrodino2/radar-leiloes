import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import urlsplit

import httpx
from langchain.chat_models import init_chat_model
from langchain_core.exceptions import OutputParserException
from pydantic import BaseModel, SecretStr, ValidationError

from radar.adapters.ia.prompts import PROMPT_EDITAL, PROMPT_MATRICULA, VERSAO_PROMPT
from radar.core.analise import (
    AnaliseEdital,
    AnaliseFalhou,
    AnaliseMatricula,
    Onus,
    TipoOnus,
    UsoModelo,
)
from radar.core.anonimizar import anonimizar, contem_dado_pessoal
from radar.core.anotacoes import Ocupacao

OLLAMA_URL_PADRAO = "http://127.0.0.1:11434"
# O padrão do Ollama (2048 tokens) cortaria em silêncio o texto de uma matrícula longa.
OLLAMA_NUM_CTX_PADRAO = 16384
# Quanto esperar a resposta do modelo (RADAR_IA_TIMEOUT_S).
TIMEOUT_PADRAO_S = 600
TEXTO_COM_CPF_CNPJ = "texto anonimizado ainda parece ter CPF/CNPJ: documento não enviado"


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


def _resumo_do_erro(erro: Exception, segredo: SecretStr | None = None) -> str:
    """Só o tipo do erro e o começo da primeira linha, sem trazer texto do documento nem a
    chave do provedor."""
    linhas = str(erro).strip().splitlines()
    primeira = linhas[0] if linhas else ""
    chave = segredo.get_secret_value() if segredo is not None else ""
    if chave:
        primeira = primeira.replace(chave, "[CHAVE]")
    primeira = anonimizar(primeira).texto[:200]
    return f"{type(erro).__name__}: {primeira}" if primeira else type(erro).__name__


def _demorou(erro: BaseException) -> bool:
    """O erro (ou o que o causou) é de tempo esgotado? Cada provedor embrulha o seu."""
    atual: BaseException | None = erro
    vistos: set[int] = set()
    while atual is not None and id(atual) not in vistos:
        if isinstance(atual, (httpx.TimeoutException, TimeoutError)):
            return True
        vistos.add(id(atual))
        atual = atual.__cause__ or atual.__context__
    return False


def _uso_da_resposta(modelo: str, bruto: Any, duracao_s: float) -> UsoModelo:
    """Os tokens que o provedor contou (`usage_metadata`); sem a contagem, zeros."""
    uso = getattr(bruto, "usage_metadata", None)
    if not isinstance(uso, dict):
        uso = {}
    entrada, saida = uso.get("input_tokens"), uso.get("output_tokens")
    return UsoModelo(
        modelo,
        entrada if isinstance(entrada, int) else 0,
        saida if isinstance(saida, int) else 0,
        duracao_s,
    )


def _criar_modelo_padrao(
    ollama_url: str, num_ctx: int, api_key: SecretStr | None, timeout_s: int
) -> Callable[[str, str], Any]:
    def criar(provedor: str, nome: str) -> Any:
        if provedor == "ollama":
            # base_url sempre explícito (OLLAMA_HOST é ignorado) e sem proxy do ambiente.
            # reasoning=False: ler a matrícula é extrair, não deduzir; o "pensar" do qwen3
            # gera milhares de tokens e, num CPU sem placa de vídeo, custa dezenas de minutos.
            return init_chat_model(
                nome,
                model_provider=provedor,
                base_url=ollama_url,
                num_ctx=num_ctx,
                reasoning=False,
                client_kwargs={"trust_env": False, "timeout": timeout_s},
            )
        extras: dict[str, Any] = {"timeout": timeout_s}
        if api_key is not None:
            extras["api_key"] = api_key
        return init_chat_model(nome, model_provider=provedor, **extras)

    return criar


class LangChainAnalyzer:
    def __init__(
        self,
        modelo: str,
        permite_externo: bool,
        criar_modelo: Callable[[str, str], Any] | None = None,
        ollama_url: str = OLLAMA_URL_PADRAO,
        ollama_num_ctx: int = OLLAMA_NUM_CTX_PADRAO,
        api_key: SecretStr | None = None,
        timeout_s: int = TIMEOUT_PADRAO_S,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._relogio = relogio
        self._modelo = modelo
        self._permite_externo = permite_externo
        self._ollama_url = ollama_url
        self._api_key = api_key
        self._timeout_s = timeout_s
        self._criar_modelo = criar_modelo or _criar_modelo_padrao(
            ollama_url, ollama_num_ctx, api_key, timeout_s
        )

    def analisar_matricula(
        self, texto: str, confianca_ocr: float | None = None
    ) -> AnaliseMatricula:
        # A nota de confiança é do fluxo (que sabe o OCR); aqui só se lê o documento.
        resposta, enviado, uso = self._invocar(PROMPT_MATRICULA, texto, _EsquemaMatricula)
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
            usos=(uso,),
        )

    def analisar_edital(self, texto: str, numero: str, endereco: str) -> AnaliseEdital:
        prompt = PROMPT_EDITAL.format(numero=numero, endereco=endereco)
        resposta, enviado, _ = self._invocar(prompt, texto, _EsquemaEdital, manter=numero)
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
        self, prompt: str, texto: str, esquema: type[T], manter: str | None = None
    ) -> tuple[T, _TextoEnviado, UsoModelo]:
        """`manter`: o número do imóvel, que fica no texto anonimizado do edital."""
        provedor, nome, externo = self._destino()
        if externo:
            texto = anonimizar(texto, manter=manter).texto
            # Última checagem, independente da anonimização: na dúvida, nada sai da máquina.
            if contem_dado_pessoal(texto, manter=manter):
                raise AnaliseFalhou(TEXTO_COM_CPF_CNPJ)
        enviado = _TextoEnviado(anonimizado=externo, tamanho=len(texto))
        # Montar o modelo é configuração (provedor, chave): o erro dela não é "fora do formato".
        try:
            modelo = self._criar_modelo(provedor, nome).with_structured_output(
                esquema, include_raw=True
            )
        except Exception as erro:
            raise AnaliseFalhou(
                f"não deu para configurar o modelo {self._modelo}: "
                f"{_resumo_do_erro(erro, self._api_key)}"
            ) from erro
        inicio = self._relogio()
        try:
            resposta = modelo.invoke([("system", prompt), ("human", texto)])
        except (ValidationError, OutputParserException) as erro:
            raise AnaliseFalhou("resposta do modelo fora do formato esperado") from erro
        except Exception as erro:
            raise self._falha_ao_consultar(provedor, erro) from erro
        duracao = self._relogio() - inicio
        # Com include_raw, formato inválido não levanta: `parsed` vem vazio.
        analisado = resposta.get("parsed") if isinstance(resposta, dict) else None
        if not isinstance(analisado, esquema):
            raise AnaliseFalhou("resposta do modelo fora do formato esperado")
        uso = _uso_da_resposta(self._modelo, resposta.get("raw"), duracao)
        return analisado, enviado, uso

    def _falha_ao_consultar(self, provedor: str, erro: Exception) -> AnaliseFalhou:
        if _demorou(erro):
            return AnaliseFalhou(f"o modelo não respondeu em {self._timeout_s} s")
        if isinstance(erro, (httpx.ConnectError, ConnectionError)):
            if provedor == "ollama":
                return AnaliseFalhou("Ollama fora do ar: rode `ollama serve`")
            return AnaliseFalhou(f"falha de conexão com o provedor {provedor}")
        return AnaliseFalhou(f"falha ao consultar o modelo: {_resumo_do_erro(erro, self._api_key)}")
