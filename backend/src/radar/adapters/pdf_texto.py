"""Texto de um PDF com o `pypdf`, sem OCR (o edital da Caixa vem com texto; a matrícula não)."""

import logging
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

# Os avisos do pypdf sobre PDF malformado só fazem barulho no log: quando o PDF não serve, o
# motivo vai na `PdfIlegivel`.
logging.getLogger("pypdf").setLevel(logging.ERROR)


class PdfIlegivel(Exception):
    """O PDF não abre ou não tem texto extraível (escaneado, por exemplo)."""


def extrair_texto_pdf(caminho: Path) -> str:
    """Junta o texto de todas as páginas.

    Arquivo que não abre, erro do `pypdf` ou texto vazio viram `PdfIlegivel`, com o motivo.
    """
    try:
        leitor = PdfReader(BytesIO(caminho.read_bytes()))
        texto = "\n".join(pagina.extract_text() for pagina in leitor.pages)
    except Exception as erro:  # num PDF estragado o pypdf falha com vários tipos de exceção
        raise PdfIlegivel(f"não foi possível ler o PDF: {erro}") from erro
    if not texto.strip():
        raise PdfIlegivel("PDF sem texto extraível (provavelmente escaneado, só imagem)")
    return texto
