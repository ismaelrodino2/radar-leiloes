import logging
from pathlib import Path

import pytest

from radar.adapters.pdf_texto import PdfIlegivel, extrair_texto_pdf
from tests.editais import PDF_COM_TEXTO, PDF_SEM_TEXTO


def test_extrai_texto(tmp_path: Path) -> None:
    caminho = tmp_path / "e.pdf"
    caminho.write_bytes(PDF_COM_TEXTO)
    assert "1º LEILÃO" in extrair_texto_pdf(caminho)


def test_pdf_corrompido(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caminho = tmp_path / "e.pdf"
    caminho.write_bytes(b"%PDF-1.4 lixo")
    with caplog.at_level(logging.WARNING), pytest.raises(PdfIlegivel, match="não foi possível ler"):
        extrair_texto_pdf(caminho)
    assert caplog.records == []  # o motivo vai no PdfIlegivel; os avisos do pypdf são ruído


def test_pdf_sem_texto(tmp_path: Path) -> None:
    caminho = tmp_path / "e.pdf"
    caminho.write_bytes(PDF_SEM_TEXTO)
    with pytest.raises(PdfIlegivel, match="sem texto"):
        extrair_texto_pdf(caminho)


def test_arquivo_ausente(tmp_path: Path) -> None:
    with pytest.raises(PdfIlegivel, match="não foi possível ler"):
        extrair_texto_pdf(tmp_path / "nao-existe.pdf")
