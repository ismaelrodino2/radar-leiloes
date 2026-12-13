from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from radar.core.analise import (
    AnaliseEdital,
    AnaliseFalhou,
    AnaliseMatricula,
    Onus,
    TextoOcr,
    TipoOnus,
    UsoModelo,
)
from radar.core.anonimizar import TextoAnonimo
from radar.core.avaliacao_ia import ErroPreco, Rotulo
from radar.servicos.avaliacao_ia import avaliar, avaliar_modelos
from tests.ia_exemplos import MATRICULA_COM_PENHORA, TRECHO_PENHORA

BOA = AnaliseMatricula(
    (Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA),),
    False,
    date(2026, 8, 28),
    "forte",
)


class OcrFalso:
    def __init__(self, texto: str, erro: Exception | None = None) -> None:
        self.texto, self.erro, self.chamadas = texto, erro, 0

    def ler_pdf(self, caminho: Path) -> TextoOcr:
        self.chamadas += 1
        if self.erro:
            raise self.erro
        return TextoOcr((self.texto,), 85.0)


class Fixo:
    def __init__(self, analise: AnaliseMatricula, erro: Exception | None = None) -> None:
        self.analise, self.erro, self.modelo = analise, erro, analise.modelo
        self.recebido: list[tuple[str, float | None]] = []

    def analisar_matricula(
        self, texto: str, confianca_ocr: float | None = None
    ) -> AnaliseMatricula:
        self.recebido.append((texto, confianca_ocr))
        if self.erro:
            raise self.erro
        return self.analise

    def analisar_edital(self, texto: str, numero: str, endereco: str) -> AnaliseEdital:
        raise AssertionError("não deve ser chamado")


ROTULO = Rotulo("m.pdf", frozenset({(TipoOnus.PENHORA, False)}), False, None)


def test_compara_dois_modelos_com_um_ocr_por_documento(tmp_path: Path) -> None:
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    analisadores = {"local": Fixo(replace(BOA, modelo="local")), "forte": Fixo(BOA)}
    ms = avaliar_modelos([ROTULO], tmp_path, ocr, analisadores, {}, anonimizar_tudo=False)
    assert [m.modelo for m in ms] == ["local", "forte"] and ocr.chamadas == 1
    assert ms[0].revocacao_onus == Decimal("1.00")


def test_anonimizar_tudo_tira_documento_que_ainda_tem_cpf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "radar.servicos.avaliacao_ia.anonimizar", lambda t: TextoAnonimo(t, 0)
    )  # anonimização falhando
    analisador = Fixo(BOA)
    r = avaliar(
        [Rotulo("m.pdf", frozenset(), None, None)],
        tmp_path,
        OcrFalso(MATRICULA_COM_PENHORA),
        {"local": analisador},
        {},
        anonimizar_tudo=True,
    )
    assert r.metricas[0].documentos == 0 and analisador.recebido == []
    assert r.entradas == []
    # o aviso nomeia só o rótulo, nunca o texto
    assert len(r.avisos) == 1 and "m.pdf" in r.avisos[0] and "000.000" not in r.avisos[0]


def test_anonimizar_tudo_manda_o_texto_anonimizado_a_todos(tmp_path: Path) -> None:
    local, forte = Fixo(replace(BOA, modelo="local")), Fixo(BOA)
    r = avaliar(
        [ROTULO],
        tmp_path,
        OcrFalso(MATRICULA_COM_PENHORA),
        {"local": local, "forte": forte},
        {},
        anonimizar_tudo=True,
    )
    assert local.recebido == forte.recebido
    assert "000.000.000-00" not in local.recebido[0][0] and "[CPF]" in local.recebido[0][0]
    assert local.recebido[0][1] == 85.0
    assert r.entradas == [(local.recebido[0][0], ROTULO)]


def test_sem_anonimizar_tudo_o_texto_vai_como_esta(tmp_path: Path) -> None:
    local = Fixo(BOA)
    avaliar([ROTULO], tmp_path, OcrFalso(MATRICULA_COM_PENHORA), {"l": local}, {}, False)
    assert local.recebido[0][0] == MATRICULA_COM_PENHORA


def test_erro_do_modelo_conta_como_erro_e_a_leva_segue(tmp_path: Path) -> None:
    ruim = Fixo(BOA, erro=AnaliseFalhou("Ollama fora do ar: rode `ollama serve`"))
    ms = avaliar_modelos(
        [ROTULO, replace(ROTULO, arquivo="n.pdf")],
        tmp_path,
        OcrFalso(MATRICULA_COM_PENHORA),
        {"ruim": ruim, "bom": Fixo(BOA)},
        {},
        anonimizar_tudo=False,
    )
    assert (ms[0].documentos, ms[0].erros) == (2, 2)
    assert (ms[1].documentos, ms[1].erros) == (2, 0)


def test_ocr_que_falha_tira_o_documento_com_aviso(tmp_path: Path) -> None:
    from radar.adapters.ocr import OcrFalhou

    r = avaliar(
        [ROTULO],
        tmp_path,
        OcrFalso("", erro=OcrFalhou("PDF ilegível")),
        {"l": Fixo(BOA)},
        {},
        False,
    )
    assert r.metricas[0].documentos == 0
    assert "m.pdf" in r.avisos[0] and "PDF ilegível" in r.avisos[0]


def test_arquivo_fora_da_pasta_e_recusado(tmp_path: Path) -> None:
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    r = avaliar(
        [Rotulo("../fora.pdf", frozenset(), None, None)],
        tmp_path,
        ocr,
        {"l": Fixo(BOA)},
        {},
        False,
    )
    assert ocr.chamadas == 0 and r.metricas[0].documentos == 0 and r.avisos


def test_custo_vem_dos_tokens_e_dos_precos(tmp_path: Path) -> None:
    uso = UsoModelo("anthropic:claude-haiku-5-5", 1_000_000, 200_000, 1.0)
    analise = replace(BOA, modelo="anthropic:claude-haiku-5-5", usos=(uso,))
    precos = {"anthropic:claude-haiku-5-5": (Decimal("1.00"), Decimal("5.00"))}
    ms = avaliar_modelos(
        [ROTULO], tmp_path, OcrFalso(MATRICULA_COM_PENHORA), {"api": Fixo(analise)}, precos, False
    )
    assert ms[0].custo_total_usd == Decimal("2.00")


def test_modelo_externo_sem_preco_e_erro(tmp_path: Path) -> None:
    uso = UsoModelo("anthropic:x", 10, 10, 1.0)
    analise = replace(BOA, modelo="anthropic:x", usos=(uso,))
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    with pytest.raises(ErroPreco, match="anthropic:x"):
        avaliar_modelos([ROTULO], tmp_path, ocr, {"anthropic:x": Fixo(analise)}, {}, False)
