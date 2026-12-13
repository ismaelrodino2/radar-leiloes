"""Lê com IA a matrícula (com OCR) e o edital de quem passa na etapa 1, poucos por vez."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    DocumentoParaAnalise,
    TentativaDeAnalise,
    documentos_para_analise,
    gravar_analise,
    gravar_texto_ocr,
    ler_configuracao,
    tentativas_de_analise,
)
from radar.adapters.ocr import OcrFalhou
from radar.core.achados_ia import recortar_edital
from radar.core.analise import (
    AnaliseEdital,
    AnaliseFalhou,
    AnaliseMatricula,
    DocumentAnalyzer,
    Ocr,
    RegistroAnalise,
)
from radar.core.documentos import TipoDocumento
from radar.servicos.avaliacao import avaliar_ativos, codigos_de_edital_vigente
from radar.servicos.documentos import caminho_seguro

# Menos que isso é página em branco ou PDF ruim: o modelo não é chamado. No edital, a camada de
# texto do PDF com menos que isso (edital escaneado) passa pelo OCR.
MINIMO_DE_CARACTERES = 500
TEXTO_CURTO = {
    TipoDocumento.MATRICULA: "OCR sem texto suficiente",
    TipoDocumento.EDITAL: "edital sem texto suficiente",
}
NUMERO_FORA_DO_EDITAL = "número do imóvel não aparece no edital"
# Erros que uma nova rodada não resolve (o texto guardado não muda): o documento sai da fila.
_ERROS_DEFINITIVOS = {
    TipoDocumento.MATRICULA: frozenset({TEXTO_CURTO[TipoDocumento.MATRICULA]}),
    TipoDocumento.EDITAL: frozenset({TEXTO_CURTO[TipoDocumento.EDITAL], NUMERO_FORA_DO_EDITAL}),
}
_ORDEM_DOS_TIPOS = list(TipoDocumento)
# Quantas vezes o modelo forte pode falhar num documento antes de ele deixar de voltar à fila.
MAXIMO_DE_FALHAS_DO_FORTE = 2


@dataclass(frozen=True)
class ResumoAnalise:
    analisadas: int
    erros: int
    pendentes: int


class _SemArquivo(Exception):
    pass


@dataclass(frozen=True)
class _Pendente:
    documento: DocumentoParaAnalise
    endereco: str


def _vale_reler(feitas: list[TentativaDeAnalise], limiar: Decimal) -> bool:
    """A última análise `ok` da matrícula não escalou e tem nota abaixo do limiar (ou nenhuma), e
    o modelo forte ainda não falhou `MAXIMO_DE_FALHAS_DO_FORTE` vezes nela (sem laço gastando
    tempo e API com um forte que sempre falha)."""
    ok = [t for t in feitas if t.ok]
    ultima = ok[-1]
    if ultima.escalou or sum(t.falhou_forte for t in ok) >= MAXIMO_DE_FALHAS_DO_FORTE:
        return False
    return ultima.confianca is None or ultima.confianca < limiar


def _pendentes(
    fabrica: sessionmaker[Session], reler_abaixo_de: Decimal | None = None
) -> list[_Pendente]:
    """A matrícula atual e o edital vigente, `baixados`, de quem passa na etapa 1 sem análise
    `ok` desse documento.

    Com `reler_abaixo_de` (só quando há modelo forte), a matrícula cuja análise `ok` não escalou e
    ficou abaixo desse limiar também entra; depois de escalar, nunca mais. Se o forte falhou
    (ficou a local), ela volta até a 2ª falha dele.
    Primeiro os nunca tentados; dentro de cada grupo, quem cabe no caixa com mais folga.
    """
    with fabrica() as sessao:
        configuracao = ler_configuracao(sessao)
        avaliacao = avaliar_ativos(sessao, configuracao) if configuracao is not None else None
        if avaliacao is None:
            return []
        passam = sorted((r for r in avaliacao.resultados if r.passou), key=lambda r: r.caixa.total)
        posicao = {r.imovel.numero: i for i, r in enumerate(passam)}
        enderecos = {r.imovel.numero: r.imovel.endereco for r in passam}
        vigentes = codigos_de_edital_vigente(sessao, (r.imovel for r in passam))
        documentos = documentos_para_analise(sessao, posicao)
        tentativas = tentativas_de_analise(sessao)
    fila: list[tuple[bool, int, int, DocumentoParaAnalise]] = []
    for doc in documentos:
        if doc.tipo is TipoDocumento.EDITAL and (
            doc.codigo is None or doc.codigo != vigentes.get(doc.numero)
        ):
            continue  # só o edital vigente; sem edital vigente, nenhum
        feitas = tentativas.get(doc.id, [])
        if any(not t.ok and t.erro in _ERROS_DEFINITIVOS[doc.tipo] for t in feitas):
            continue
        if any(t.ok for t in feitas) and not (
            reler_abaixo_de is not None
            and doc.tipo is TipoDocumento.MATRICULA
            and _vale_reler(feitas, reler_abaixo_de)
        ):
            continue
        fila.append((bool(feitas), posicao[doc.numero], _ORDEM_DOS_TIPOS.index(doc.tipo), doc))
    fila.sort(key=lambda item: item[:3])
    return [_Pendente(item[3], enderecos[item[3].numero]) for item in fila]


def _ler_texto(
    fabrica: sessionmaker[Session], doc: DocumentoParaAnalise, ocr: Ocr, dados_dir: Path
) -> tuple[str, float | None]:
    """O texto guardado do documento; sem ele, faz o OCR do PDF e guarda o resultado.

    O OCR guardado nunca é refeito. No edital, a camada de texto do PDF (sem confiança de OCR)
    com menos de `MINIMO_DE_CARACTERES` é de um edital escaneado: aí vale o OCR.
    """
    guardado = (doc.texto or "").strip()
    curto_sem_ocr = (
        doc.tipo is TipoDocumento.EDITAL
        and doc.confianca_ocr is None
        and len(guardado) < MINIMO_DE_CARACTERES
    )
    if doc.texto is not None and guardado and not curto_sem_ocr:
        return doc.texto, doc.confianca_ocr
    caminho = caminho_seguro(dados_dir, doc.arquivo) if doc.arquivo else None
    if caminho is None:
        raise _SemArquivo(f"PDF não encontrado na pasta de dados ({doc.arquivo or 'sem arquivo'})")
    lido = ocr.ler_pdf(caminho)
    texto = lido.texto.replace("\x00", "")
    with fabrica.begin() as sessao:
        gravar_texto_ocr(sessao, doc.id, texto, lido.confianca_media)
    return texto, lido.confianca_media


def _analisar(
    fabrica: sessionmaker[Session],
    pendente: _Pendente,
    ocr: Ocr,
    analisador: DocumentAnalyzer,
    dados_dir: Path,
    agora: datetime,
    relogio: Callable[[], float],
) -> RegistroAnalise:
    doc = pendente.documento
    inicio = relogio()
    analise: AnaliseMatricula | AnaliseEdital | None = None
    erro: str | None = None
    confianca = doc.confianca_ocr
    try:
        texto, confianca = _ler_texto(fabrica, doc, ocr, dados_dir)
        if len(texto.strip()) < MINIMO_DE_CARACTERES:
            erro = TEXTO_CURTO[doc.tipo]
        elif doc.tipo is TipoDocumento.MATRICULA:
            analise = analisador.analisar_matricula(texto, confianca)
        else:
            # O modelo lê só a parte em volta do número; a conferência usa o texto inteiro.
            recorte = recortar_edital(texto, doc.numero)
            if recorte is None:
                erro = NUMERO_FORA_DO_EDITAL
            else:
                analise = analisador.analisar_edital(recorte, doc.numero, pendente.endereco)
    except (OcrFalhou, AnaliseFalhou, _SemArquivo) as falha:
        erro = str(falha)
    registro = RegistroAnalise(
        documento_id=doc.id,
        numero=doc.numero,
        tipo=doc.tipo,
        modelo=analise.modelo if analise is not None else analisador.modelo,
        criada_em=agora,
        ok=analise is not None,
        analise=analise,
        texto=None,
        erro=erro,
        duracao_ms=round((relogio() - inicio) * 1000),
        confianca_ocr=confianca,
    )
    with fabrica.begin() as sessao:
        gravar_analise(sessao, registro)
    return registro


def analisar_pendentes(
    fabrica: sessionmaker[Session],
    ocr: Ocr,
    analisador: DocumentAnalyzer,
    dados_dir: Path,
    agora: datetime,
    limite: int = 5,
    relogio: Callable[[], float] = time.monotonic,
    ao_registrar: Callable[[RegistroAnalise], None] | None = None,
    reler_abaixo_de: Decimal | None = None,
) -> ResumoAnalise:
    """Lê com IA até `limite` documentos pendentes; cada falha vira uma análise com erro.

    O OCR fica guardado no documento e não é refeito. Texto curto demais, ou edital sem o número
    do imóvel, não vai ao modelo e tira o documento da fila; os outros erros (OCR, Ollama fora do
    ar, modelo que não respondeu a tempo) voltam na próxima rodada.
    `ao_registrar` recebe cada análise assim que ela é gravada (a CLI mostra o andamento).
    `reler_abaixo_de`: o limiar de confiança; passe só com modelo forte configurado, para a
    matrícula de nota baixa voltar à fila uma vez e escalar.
    """
    fila = _pendentes(fabrica, reler_abaixo_de)
    analisadas = erros = 0
    for pendente in fila[:limite]:
        registro = _analisar(fabrica, pendente, ocr, analisador, dados_dir, agora, relogio)
        if registro.ok:
            analisadas += 1
        else:
            erros += 1
        if ao_registrar is not None:
            ao_registrar(registro)
    # Pendentes: o que entra na próxima execução, inclusive o que deu erro agora (volta).
    return ResumoAnalise(analisadas, erros, len(_pendentes(fabrica, reler_abaixo_de)))
