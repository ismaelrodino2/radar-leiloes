from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from radar.adapters.ambiente import Ambiente
from radar.adapters.ia.fluxo import FluxoAnaliseMatricula, chave_do_modelo, criar_analisador
from radar.adapters.ia.langchain_analyzer import LangChainAnalyzer
from radar.core.analise import (
    AnaliseEdital,
    AnaliseFalhou,
    AnaliseMatricula,
    Onus,
    TipoOnus,
    UsoModelo,
)
from radar.core.anonimizar import anonimizar
from tests.ia_exemplos import MATRICULA_COM_PENHORA, TRECHO_PENHORA

HOJE = date(2026, 12, 12)


class Fixo:
    def __init__(
        self,
        analise: AnaliseMatricula | None = None,
        erro: Exception | None = None,
        modelo: str = "fixo",
    ) -> None:
        self.analise, self.erro, self.chamadas, self.modelo = analise, erro, 0, modelo
        self.recebido: list[tuple[str, float | None]] = []
        self.editais: list[tuple[str, str, str]] = []

    def analisar_matricula(
        self, texto: str, confianca_ocr: float | None = None
    ) -> AnaliseMatricula:
        self.chamadas += 1
        self.recebido.append((texto, confianca_ocr))
        if self.erro:
            raise self.erro
        assert self.analise is not None
        return self.analise

    def analisar_edital(self, texto: str, numero: str, endereco: str) -> AnaliseEdital:
        self.editais.append((texto, numero, endereco))
        return AnaliseEdital(None, None, self.modelo)


# Sem nada sobre a fração ideal (fração sem trecho que confira tiraria pontos).
BOA = AnaliseMatricula((Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA),), None, None, "forte")
RUIM = AnaliseMatricula(
    (Onus(TipoOnus.PENHORA, "R-9", False, "TRECHO INVENTADO NO R-9"),), None, None, "local"
)


def _fluxo(local: Fixo, forte: Fixo | None) -> FluxoAnaliseMatricula:
    return FluxoAnaliseMatricula(local, forte, Decimal("0.7"), lambda: HOJE)


def test_confianca_alta_nao_escala() -> None:
    forte = Fixo(BOA)
    a = _fluxo(Fixo(replace(BOA, modelo="local")), forte).analisar_matricula(
        MATRICULA_COM_PENHORA, 85.0
    )
    assert a.modelo == "local" and not a.escalou and forte.chamadas == 0
    assert a.confianca == Decimal("1.00") and a.motivos_confianca == ()


def test_confianca_baixa_escala_uma_vez() -> None:
    forte = Fixo(BOA)
    a = _fluxo(Fixo(RUIM), forte).analisar_matricula(MATRICULA_COM_PENHORA, 85.0)
    assert a.modelo == "forte" and a.escalou and forte.chamadas == 1
    assert a.confianca == Decimal("1.00")


def test_a_confianca_do_ocr_chega_ao_calculo() -> None:
    # OCR ruim (50) tira 0,3 de uma análise perfeita: 0,70 não é menor que o limiar, não escala.
    forte = Fixo(BOA)
    a = _fluxo(Fixo(BOA), forte).analisar_matricula(MATRICULA_COM_PENHORA, 50.0)
    assert a.confianca == Decimal("0.70") and not a.escalou and forte.chamadas == 0
    assert a.motivos_confianca == ("OCR com confiança 50",)


def test_forte_pior_fica_a_local_e_registra_as_duas_notas() -> None:
    pior = replace(RUIM, onus=RUIM.onus * 2, modelo="forte")
    a = _fluxo(Fixo(RUIM), Fixo(pior)).analisar_matricula(MATRICULA_COM_PENHORA, 85.0)
    assert a.modelo == "local" and a.escalou and a.confianca == Decimal("0.60")
    assert any("0.20" in m and "local" in m for m in a.motivos_confianca)


def test_empate_fica_a_local() -> None:
    forte = replace(RUIM, modelo="forte")
    a = _fluxo(Fixo(RUIM), Fixo(forte)).analisar_matricula(MATRICULA_COM_PENHORA, 85.0)
    assert a.modelo == "local" and a.escalou


def test_sem_forte_fica_a_local_com_nota_baixa() -> None:
    a = _fluxo(Fixo(RUIM), None).analisar_matricula(MATRICULA_COM_PENHORA, 85.0)
    assert a.modelo == "local" and a.confianca == Decimal("0.60") and not a.escalou
    assert a.motivos_confianca == ("trecho do R-9 não encontrado",)


def test_os_dois_falham() -> None:
    fluxo = _fluxo(
        Fixo(erro=AnaliseFalhou("Ollama fora do ar")), Fixo(erro=AnaliseFalhou("sem crédito"))
    )
    with pytest.raises(AnaliseFalhou, match="Ollama fora do ar.*sem crédito"):
        fluxo.analisar_matricula("x" * 600, None)


def test_local_falha_e_forte_resolve() -> None:
    forte = Fixo(BOA)
    a = _fluxo(Fixo(erro=AnaliseFalhou("Ollama fora do ar")), forte).analisar_matricula(
        MATRICULA_COM_PENHORA, 85.0
    )
    assert a.modelo == "forte" and a.escalou and forte.chamadas == 1 and not a.falhou_forte
    assert a.motivos_confianca == ("modelo local falhou: Ollama fora do ar",)


def test_motivo_da_falha_do_local_sai_anonimizado_e_curto() -> None:
    erro = AnaliseFalhou("falha: CPF 000.000.000-00 " + "x" * 400 + "\nsegunda linha")
    a = _fluxo(Fixo(erro=erro), Fixo(BOA)).analisar_matricula(MATRICULA_COM_PENHORA, 85.0)
    [motivo] = a.motivos_confianca
    assert motivo.startswith("modelo local falhou: falha: CPF [CPF] ")
    assert "segunda" not in motivo and len(motivo) <= len("modelo local falhou: ") + 200


class ModeloFalso:
    """Imita o modelo do LangChain com `with_structured_output(..., include_raw=True)`."""

    def __init__(self, resposta: dict[str, Any]) -> None:
        self.resposta = resposta
        self.recebido: list[Any] = []
        self.esquema: Any = None

    def with_structured_output(self, esquema: Any, include_raw: bool = False) -> "ModeloFalso":
        self.esquema = esquema
        return self

    def invoke(self, mensagens: Any) -> dict[str, Any]:
        self.recebido.append(mensagens)
        return {"raw": None, "parsed": self.esquema.model_validate(self.resposta)}


def test_escalada_para_forte_externo_de_verdade_manda_texto_anonimizado() -> None:
    resposta = {
        "onus": [{"tipo": "penhora", "ato": "R-4", "cancelado": False, "trecho": TRECHO_PENHORA}],
        "fracao_ideal": None,
        "data_certidao": None,
    }
    falso = ModeloFalso(resposta)
    forte = LangChainAnalyzer(
        "anthropic:claude-haiku-5-5", True, criar_modelo=lambda provedor, nome: falso
    )
    a = FluxoAnaliseMatricula(Fixo(RUIM), forte, Decimal("0.7"), lambda: HOJE).analisar_matricula(
        MATRICULA_COM_PENHORA, 85.0
    )
    [[(_, _prompt), (_, enviado)]] = falso.recebido
    assert enviado == anonimizar(MATRICULA_COM_PENHORA).texto
    assert "000.000.000-00" not in enviado and "FULANO" not in enviado
    assert a.modelo == "anthropic:claude-haiku-5-5" and a.escalou and a.anonimizado
    assert a.confianca == Decimal("1.00")


def test_local_falha_sem_forte_repassa_o_erro() -> None:
    with pytest.raises(AnaliseFalhou, match="^Ollama fora do ar$"):
        _fluxo(Fixo(erro=AnaliseFalhou("Ollama fora do ar")), None).analisar_matricula("x", None)


def test_forte_falha_depois_do_local_manter_o_local_com_o_motivo() -> None:
    forte = Fixo(erro=AnaliseFalhou("sem crédito: CPF 000.000.000-00"))
    a = _fluxo(Fixo(RUIM), forte).analisar_matricula(MATRICULA_COM_PENHORA, 85.0)
    # A escalada não aconteceu de fato: o documento pode voltar à fila (até 2 falhas do forte).
    assert a.modelo == "local" and not a.escalou and a.falhou_forte
    assert a.confianca == Decimal("0.60")
    falhou = [m for m in a.motivos_confianca if m.startswith("modelo forte falhou: ")]
    assert len(falhou) == 1 and "sem crédito" in falhou[0] and "000.000.000-00" not in falhou[0]


def test_soma_o_uso_dos_dois_modelos() -> None:
    uso_local = (UsoModelo("local", 100, 10, 1.5),)
    uso_forte = (UsoModelo("forte", 200, 20, 0.5),)
    local = replace(RUIM, usos=uso_local)
    forte = Fixo(replace(BOA, usos=uso_forte))
    a = _fluxo(Fixo(local), forte).analisar_matricula(MATRICULA_COM_PENHORA, 85.0)
    assert a.usos == uso_local + uso_forte
    sem_escalar = _fluxo(Fixo(replace(BOA, usos=uso_local)), None)
    assert sem_escalar.analisar_matricula(MATRICULA_COM_PENHORA, 85.0).usos == uso_local


def test_edital_passa_direto_para_o_local() -> None:
    local, forte = Fixo(modelo="local"), Fixo(BOA)
    e = _fluxo(local, forte).analisar_edital("texto", "123", "RUA EXEMPLO")
    assert e.modelo == "local" and local.editais == [("texto", "123", "RUA EXEMPLO")]
    assert forte.editais == [] and forte.chamadas == 0


def test_o_texto_vai_igual_para_os_dois_modelos() -> None:
    local, forte = Fixo(RUIM), Fixo(BOA)
    _fluxo(local, forte).analisar_matricula(MATRICULA_COM_PENHORA, 85.0)
    assert local.recebido == forte.recebido == [(MATRICULA_COM_PENHORA, 85.0)]


def _ambiente(**campos: object) -> Ambiente:
    return Ambiente(_env_file=None, database_url="postgresql+pg8000://x", **campos)  # type: ignore[arg-type]


def test_sem_modelo_forte_nao_monta_forte() -> None:
    fluxo = criar_analisador(_ambiente())
    assert fluxo.forte is None and fluxo.aviso is None
    assert fluxo.modelo == "ollama:qwen3:8b"


def test_forte_externo_sem_licenca_nao_e_montado_e_avisa() -> None:
    ambiente = _ambiente(modelo_ia_forte="anthropic:claude-haiku-5-5", ia_permite_externo=False)
    fluxo = criar_analisador(ambiente)
    assert fluxo.forte is None
    assert fluxo.aviso == "modelo forte externo desligado: RADAR_IA_PERMITE_EXTERNO=false"


def test_forte_externo_com_licenca_e_montado() -> None:
    ambiente = _ambiente(
        modelo_ia_forte="anthropic:claude-haiku-5-5",
        ia_permite_externo=True,
        ANTHROPIC_API_KEY="chave-falsa",
    )
    fluxo = criar_analisador(ambiente)
    assert fluxo.forte is not None and fluxo.forte.modelo == "anthropic:claude-haiku-5-5"
    assert fluxo.aviso is None


def test_forte_externo_sem_chave_nao_e_montado_e_avisa(monkeypatch: pytest.MonkeyPatch) -> None:
    # Sem a chave, o forte falharia em toda matrícula e gastaria a escalada de cada uma.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    ambiente = _ambiente(modelo_ia_forte="anthropic:claude-haiku-5-5", ia_permite_externo=True)
    fluxo = criar_analisador(ambiente)
    assert fluxo.forte is None
    assert fluxo.aviso == "modelo forte desligado: falta ANTHROPIC_API_KEY"


def test_forte_ollama_local_maior_nao_precisa_de_licenca() -> None:
    fluxo = criar_analisador(_ambiente(modelo_ia_forte="ollama:qwen3:32b"))
    assert fluxo.forte is not None and fluxo.aviso is None


def test_forte_mal_escrito_nao_e_montado_e_avisa() -> None:
    fluxo = criar_analisador(_ambiente(modelo_ia_forte="semprovedor"))
    assert fluxo.forte is None and fluxo.aviso is not None and "provedor:modelo" in fluxo.aviso


def test_limiar_vem_do_ambiente() -> None:
    assert _ambiente().ia_confianca_minima == Decimal("0.7")
    assert criar_analisador(_ambiente(ia_confianca_minima="0.5")).limiar == Decimal("0.5")


def test_cada_modelo_recebe_a_chave_do_seu_provedor() -> None:
    ambiente = _ambiente(ANTHROPIC_API_KEY="chave-anthropic", OPENAI_API_KEY="chave-openai")
    openai = chave_do_modelo(ambiente, "openai:gpt-5.4-mini")
    anthropic = chave_do_modelo(ambiente, "anthropic:claude-haiku-5-5")
    assert openai is not None and openai.get_secret_value() == "chave-openai"
    assert anthropic is not None and anthropic.get_secret_value() == "chave-anthropic"
    assert chave_do_modelo(ambiente, "ollama:qwen3:8b") is None


def test_forte_openai_com_licenca_e_chave_e_montado() -> None:
    ambiente = _ambiente(
        modelo_ia_forte="openai:gpt-5.4-mini", ia_permite_externo=True, OPENAI_API_KEY="chave"
    )
    fluxo = criar_analisador(ambiente)
    assert fluxo.forte is not None and fluxo.forte.modelo == "openai:gpt-5.4-mini"
    assert fluxo.aviso is None


def test_forte_openai_sem_chave_avisa(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    ambiente = _ambiente(
        modelo_ia_forte="openai:gpt-5.4-mini", ia_permite_externo=True, ANTHROPIC_API_KEY="outra"
    )
    fluxo = criar_analisador(ambiente)
    assert fluxo.forte is None
    assert fluxo.aviso == "modelo forte desligado: falta OPENAI_API_KEY"
