"""Compara modelos na leitura de matrículas rotuladas à mão (`radar ia avaliar`)."""

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from radar.adapters.ocr import OcrFalhou
from radar.core.analise import AnaliseFalhou, DocumentAnalyzer, Ocr
from radar.core.anonimizar import anonimizar, contem_dado_pessoal
from radar.core.avaliacao_ia import MetricasModelo, ResultadoDocumento, Rotulo, custo, resumir


@dataclass(frozen=True)
class Avaliacao:
    metricas: list[MetricasModelo]
    # (texto anonimizado, rótulo) dos documentos avaliados, para o dataset do LangSmith.
    entradas: list[tuple[str, Rotulo]] = field(default_factory=list)
    # Documentos que ficaram de fora; cada aviso nomeia só o rótulo `arquivo`, nunca o texto.
    avisos: list[str] = field(default_factory=list)


def _caminho(pasta: Path, arquivo: str) -> Path | None:
    raiz = pasta.resolve()
    caminho = (raiz / arquivo).resolve()
    return caminho if caminho.is_relative_to(raiz) else None


def avaliar(
    rotulos: Sequence[Rotulo],
    pasta: Path,
    ocr: Ocr,
    analisadores: Mapping[str, DocumentAnalyzer],
    precos: Mapping[str, tuple[Decimal, Decimal]],
    anonimizar_tudo: bool,
) -> Avaliacao:
    """OCR uma vez por PDF, cada analisador em cada documento, resumo por modelo.

    Com `anonimizar_tudo`, todos os analisadores recebem o mesmo texto anonimizado; se ele ainda
    tem CPF ou CNPJ, o documento sai da avaliação.
    """
    resultados: dict[str, list[ResultadoDocumento]] = {nome: [] for nome in analisadores}
    entradas: list[tuple[str, Rotulo]] = []
    avisos: list[str] = []
    for rotulo in rotulos:
        caminho = _caminho(pasta, rotulo.arquivo)
        if caminho is None:
            avisos.append(f"{rotulo.arquivo}: fora da pasta da avaliação; documento ignorado")
            continue
        try:
            lido = ocr.ler_pdf(caminho)
        except OcrFalhou as erro:
            avisos.append(f"{rotulo.arquivo}: OCR falhou ({erro}); documento ignorado")
            continue
        anonimo = anonimizar(lido.texto).texto
        if anonimizar_tudo and contem_dado_pessoal(anonimo):
            avisos.append(
                f"{rotulo.arquivo}: ainda tem dado pessoal depois de anonimizar; "
                "documento fora da avaliação"
            )
            continue
        texto = anonimo if anonimizar_tudo else lido.texto
        entradas.append((anonimo, rotulo))
        for nome, analisador in analisadores.items():
            inicio = time.monotonic()
            try:
                analise = analisador.analisar_matricula(texto, lido.confianca_media)
            except AnaliseFalhou as erro:
                resultados[nome].append(
                    ResultadoDocumento(
                        rotulo, None, str(erro), time.monotonic() - inicio, Decimal(0)
                    )
                )
                continue
            duracao = time.monotonic() - inicio
            gasto = sum((custo(uso, precos) for uso in analise.usos), Decimal(0))
            resultados[nome].append(ResultadoDocumento(rotulo, analise, None, duracao, gasto))
    return Avaliacao([resumir(nome, r) for nome, r in resultados.items()], entradas, avisos)


def avaliar_modelos(
    rotulos: Sequence[Rotulo],
    pasta: Path,
    ocr: Ocr,
    analisadores: Mapping[str, DocumentAnalyzer],
    precos: Mapping[str, tuple[Decimal, Decimal]],
    anonimizar_tudo: bool,
) -> list[MetricasModelo]:
    return avaliar(rotulos, pasta, ocr, analisadores, precos, anonimizar_tudo).metricas
