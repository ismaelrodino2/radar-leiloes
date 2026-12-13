"""Fluxo LangGraph da leitura da matrícula: modelo local, checagem de confiança e, só quando a
nota fica baixa, uma chamada ao modelo forte."""

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import SecretStr

from radar.adapters.ambiente import Ambiente
from radar.adapters.ia import langchain_analyzer
from radar.core.analise import (
    AnaliseEdital,
    AnaliseFalhou,
    AnaliseMatricula,
    DocumentAnalyzer,
    UsoModelo,
)
from radar.core.anonimizar import anonimizar
from radar.core.confianca import Confianca, avaliar_confianca

AVISO_FORTE_EXTERNO_DESLIGADO = "modelo forte externo desligado: RADAR_IA_PERMITE_EXTERNO=false"
# A variável da chave de cada provedor externo que o `Ambiente` conhece.
_CHAVE_DO_PROVEDOR = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


def chave_do_modelo(ambiente: Ambiente, modelo: str) -> SecretStr | None:
    """A chave do provedor do modelo ("openai:..." usa OPENAI_API_KEY); o Ollama não tem."""
    provedor, _, _ = modelo.partition(":")
    chaves = {"anthropic": ambiente.anthropic_api_key, "openai": ambiente.openai_api_key}
    return chaves.get(provedor)


_TAMANHO_DA_MENSAGEM = 200


class _Estado(TypedDict, total=False):
    texto: str
    confianca_ocr: float | None
    local: AnaliseMatricula | None
    erro_local: str | None
    nota_local: Confianca | None
    forte_chamado: bool
    forte: AnaliseMatricula | None
    erro_forte: str | None
    nota_forte: Confianca | None
    resultado: AnaliseMatricula | None
    erro: str | None


def _mensagem_curta(erro: AnaliseFalhou) -> str:
    """O texto do erro sem dado pessoal (o modelo forte é externo) e curto."""
    primeira = (str(erro).strip().splitlines() or [""])[0]
    return anonimizar(primeira).texto[:_TAMANHO_DA_MENSAGEM]


class FluxoAnaliseMatricula:
    """`DocumentAnalyzer` que lê a matrícula com o modelo local, confere a confiança por código e
    chama o modelo forte uma única vez se ela ficar abaixo do limiar.

    `forte` já vem com a licença de uso externo conferida (veja `criar_analisador`). O edital não
    escala: vai direto para o modelo local.
    """

    def __init__(
        self,
        local: DocumentAnalyzer,
        forte: DocumentAnalyzer | None,
        limiar: Decimal,
        hoje: Callable[[], date],
        aviso: str | None = None,
    ) -> None:
        self.local, self.forte, self.limiar, self.aviso = local, forte, limiar, aviso
        self._hoje = hoje
        self._grafo = self._montar()

    @property
    def modelo(self) -> str:
        return self.local.modelo

    def conferir(self) -> None:
        """Recusa, sem chamar modelo, a configuração do local que mandaria texto para fora."""
        conferir = getattr(self.local, "conferir", None)
        if conferir is not None:
            conferir()

    def analisar_edital(self, texto: str, numero: str, endereco: str) -> AnaliseEdital:
        return self.local.analisar_edital(texto, numero, endereco)

    def analisar_matricula(
        self, texto: str, confianca_ocr: float | None = None
    ) -> AnaliseMatricula:
        final: dict[str, Any] = self._grafo.invoke({"texto": texto, "confianca_ocr": confianca_ocr})
        resultado: AnaliseMatricula | None = final.get("resultado")
        if resultado is None:
            raise AnaliseFalhou(final.get("erro") or "a leitura da matrícula não deu resultado")
        return resultado

    # --- grafo -------------------------------------------------------------------------------

    def _montar(self) -> CompiledStateGraph[_Estado, None, _Estado, _Estado]:
        grafo = StateGraph(_Estado)
        nos = {
            "extrair_local": self._extrair_local,
            "checar": self._checar,
            "extrair_forte": self._extrair_forte,
            "checar_forte": self._checar_forte,
            "escolher": self._escolher,
        }
        for nome, no in nos.items():
            # Os stubs do LangGraph não reconhecem o TypedDict `total=False` como entrada de nó.
            grafo.add_node(nome, no)  # type: ignore[call-overload]
        grafo.add_edge(START, "extrair_local")
        grafo.add_edge("extrair_local", "checar")
        grafo.add_conditional_edges("checar", self._precisa_do_forte)
        grafo.add_edge("extrair_forte", "checar_forte")
        grafo.add_edge("checar_forte", "escolher")
        grafo.add_edge("escolher", END)
        return grafo.compile()

    def _nota(self, analise: AnaliseMatricula, estado: _Estado) -> Confianca:
        return avaliar_confianca(
            analise, estado["texto"], estado.get("confianca_ocr"), self._hoje()
        )

    def _extrair_local(self, estado: _Estado) -> dict[str, Any]:
        try:
            analise = self.local.analisar_matricula(estado["texto"], estado.get("confianca_ocr"))
        except AnaliseFalhou as erro:
            return {"local": None, "erro_local": str(erro)}
        return {"local": analise, "erro_local": None}

    def _checar(self, estado: _Estado) -> dict[str, Any]:
        local = estado.get("local")
        return {"nota_local": self._nota(local, estado) if local is not None else None}

    def _precisa_do_forte(self, estado: _Estado) -> Literal["extrair_forte", "escolher"]:
        if self.forte is None:
            return "escolher"
        nota = estado.get("nota_local")
        if nota is None or nota.valor < self.limiar:
            return "extrair_forte"
        return "escolher"

    def _extrair_forte(self, estado: _Estado) -> dict[str, Any]:
        assert self.forte is not None
        try:
            analise = self.forte.analisar_matricula(estado["texto"], estado.get("confianca_ocr"))
        except AnaliseFalhou as erro:
            return {"forte_chamado": True, "forte": None, "erro_forte": str(erro)}
        return {"forte_chamado": True, "forte": analise, "erro_forte": None}

    def _checar_forte(self, estado: _Estado) -> dict[str, Any]:
        forte = estado.get("forte")
        return {"nota_forte": self._nota(forte, estado) if forte is not None else None}

    def _escolher(self, estado: _Estado) -> dict[str, Any]:
        local, forte = estado.get("local"), estado.get("forte")
        nota_local, nota_forte = estado.get("nota_local"), estado.get("nota_forte")
        # Escalou só se o forte respondeu; se ele falhou, fica a local e o documento pode voltar.
        escalou = forte is not None
        falhou_forte = bool(estado.get("forte_chamado")) and forte is None
        extras: list[str] = []
        if local is None and forte is None:
            mensagens = [m for m in (estado.get("erro_local"), estado.get("erro_forte")) if m]
            return {"resultado": None, "erro": "; ".join(mensagens)}
        if (
            forte is not None
            and nota_forte is not None
            and (local is None or nota_local is None or nota_forte.valor > nota_local.valor)
        ):
            escolhida, nota = forte, nota_forte
            if local is None:
                motivo = _mensagem_curta(AnaliseFalhou(estado.get("erro_local") or ""))
                extras.append(f"modelo local falhou: {motivo}")
        else:
            assert local is not None and nota_local is not None
            escolhida, nota = local, nota_local
            if forte is not None and nota_forte is not None:
                extras.append(
                    f"modelo forte deu nota {nota_forte.valor}, que não superou a do local "
                    f"({nota_local.valor}): ficou a análise local"
                )
            elif falhou_forte:
                motivo = _mensagem_curta(AnaliseFalhou(estado.get("erro_forte") or ""))
                extras.append(f"modelo forte falhou: {motivo}")
        usos: tuple[UsoModelo, ...] = (local.usos if local else ()) + (forte.usos if forte else ())
        resultado = replace(
            escolhida,
            confianca=nota.valor,
            motivos_confianca=(*nota.motivos, *extras),
            escalou=escalou,
            usos=usos,
            falhou_forte=falhou_forte,
        )
        return {"resultado": resultado, "erro": None}


def criar_analisador(ambiente: Ambiente) -> FluxoAnaliseMatricula:
    """Monta o fluxo a partir do ambiente.

    O modelo forte só existe com `RADAR_MODELO_IA_FORTE`. Ele passa pela mesma conferência de
    privacidade do local: forte externo sem `RADAR_IA_PERMITE_EXTERNO` não é montado (o `aviso`
    do fluxo diz isso), então nenhum texto sem anonimizar sai da máquina. Forte externo sem a
    chave do provedor também não: ele falharia em toda matrícula.
    """

    def criar(modelo: str) -> langchain_analyzer.LangChainAnalyzer:
        return langchain_analyzer.LangChainAnalyzer(
            modelo,
            ambiente.ia_permite_externo,
            ollama_url=ambiente.ollama_url,
            ollama_num_ctx=ambiente.ollama_num_ctx,
            api_key=chave_do_modelo(ambiente, modelo),
            timeout_s=ambiente.ia_timeout_s,
        )

    local = criar(ambiente.modelo_ia)
    forte: DocumentAnalyzer | None = None
    aviso: str | None = None
    if ambiente.modelo_ia_forte:
        candidato = criar(ambiente.modelo_ia_forte)
        try:
            candidato.conferir()
        except AnaliseFalhou as erro:
            if "RADAR_IA_PERMITE_EXTERNO" in str(erro):
                aviso = AVISO_FORTE_EXTERNO_DESLIGADO
            else:
                aviso = f"modelo forte desligado: {erro}"
        else:
            provedor, _ = langchain_analyzer.separar_modelo(ambiente.modelo_ia_forte)
            variavel = _CHAVE_DO_PROVEDOR.get(provedor)
            if variavel is not None and chave_do_modelo(ambiente, ambiente.modelo_ia_forte) is None:
                aviso = f"modelo forte desligado: falta {variavel}"
            else:
                forte = candidato
    return FluxoAnaliseMatricula(local, forte, ambiente.ia_confianca_minima, date.today, aviso)
