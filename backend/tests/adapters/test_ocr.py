import subprocess
from pathlib import Path

import pytest

from radar.adapters.ambiente import carregar_ambiente
from radar.adapters.ocr import OcrFalhou, OcrTesseract, dividir_comando, renderizar_paginas
from radar.core.analise import TextoOcr

TSV = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    "5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t90\tMATRÍCULA\n"
    "5\t1\t1\t1\t1\t2\t0\t0\t1\t1\t80\tN.\n"
    "5\t1\t1\t1\t2\t1\t0\t0\t1\t1\t70\tR-1\n"
    "5\t1\t1\t1\t2\t2\t0\t0\t1\t1\t-1\t\n"
)
URL = "postgresql+pg8000://u:s@127.0.0.1:5432/radar"


def test_le_tsv_por_linha_e_media_de_confianca(tmp_path: Path) -> None:
    chamadas: list[list[str]] = []

    tempos: list[int] = []

    def executar(cmd, input, capture_output, check, timeout):  # type: ignore[no-untyped-def]
        chamadas.append(cmd)
        tempos.append(timeout)
        return subprocess.CompletedProcess(cmd, 0, TSV.encode("utf-8"), b"")

    ocr = OcrTesseract(["tesseract"], renderizar=lambda c: [b"png1", b"png2"], executar=executar)
    r = ocr.ler_pdf(tmp_path / "m.pdf")
    assert r.paginas == ("MATRÍCULA N.\nR-1", "MATRÍCULA N.\nR-1")
    assert r.confianca_media == pytest.approx(80.0)
    assert chamadas[0] == ["tesseract", "stdin", "stdout", "-l", "por", "tsv"]
    assert r.texto == "MATRÍCULA N.\nR-1\n\nMATRÍCULA N.\nR-1"
    assert tempos == [120, 120]


TSV_PARAGRAFOS = (
    TSV.splitlines()[0] + "\n"
    "5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t90\tR-1\n"
    "5\t1\t1\t1\t1\t2\t0\t0\t1\t1\t90\tCOMPRA\n"
    "5\t1\t1\t1\t2\t1\t0\t0\t1\t1\t90\tE\n"
    "5\t1\t1\t2\t1\t1\t0\t0\t1\t1\t90\tR-2\n"
    "5\t1\t2\t1\t1\t1\t0\t0\t1\t1\t90\tAV-3\n"
    "5\t1\t2\t1\t2\t1\t0\t0\t1\t1\t90\tCONSOLIDAÇÃO\n"
)


def test_paragrafos_e_blocos_ficam_separados_por_linha_em_branco(tmp_path: Path) -> None:
    def executar(cmd, **k):  # type: ignore[no-untyped-def]
        return subprocess.CompletedProcess(cmd, 0, TSV_PARAGRAFOS.encode("utf-8"), b"")

    r = OcrTesseract(["tesseract"], renderizar=lambda c: [b"x"], executar=executar).ler_pdf(
        tmp_path / "m.pdf"
    )
    # Linhas do mesmo parágrafo: uma quebra; outro parágrafo ou bloco: linha em branco.
    assert r.paginas == ("R-1 COMPRA\nE\n\nR-2\n\nAV-3\nCONSOLIDAÇÃO",)


def test_pagina_sem_palavras_fica_vazia_e_sem_confianca(tmp_path: Path) -> None:
    cab = TSV.splitlines()[0] + "\n"

    def executar(cmd, **k):  # type: ignore[no-untyped-def]
        return subprocess.CompletedProcess(cmd, 0, cab.encode("utf-8"), b"")

    r = OcrTesseract(["tesseract"], renderizar=lambda c: [b"x"], executar=executar).ler_pdf(
        tmp_path / "m.pdf"
    )
    assert r.paginas == ("",)
    assert r.confianca_media is None


def test_comando_inexistente(tmp_path: Path) -> None:
    def executar(*a, **k):  # type: ignore[no-untyped-def]
        raise FileNotFoundError("tesseract")

    with pytest.raises(OcrFalhou, match="RADAR_OCR_COMANDO"):
        OcrTesseract(["tesseract"], renderizar=lambda c: [b"x"], executar=executar).ler_pdf(
            tmp_path / "m.pdf"
        )


def test_saida_com_erro(tmp_path: Path) -> None:
    def executar(cmd, **k):  # type: ignore[no-untyped-def]
        return subprocess.CompletedProcess(cmd, 1, b"", b"Error opening data file por.traineddata")

    with pytest.raises(OcrFalhou, match="por.traineddata"):
        OcrTesseract(["tesseract"], renderizar=lambda c: [b"x"], executar=executar).ler_pdf(
            tmp_path / "m.pdf"
        )


def test_timeout_vira_erro(tmp_path: Path) -> None:
    def executar(*a, **k):  # type: ignore[no-untyped-def]
        raise subprocess.TimeoutExpired("tesseract", 120)

    with pytest.raises(OcrFalhou, match="120"):
        OcrTesseract(["tesseract"], renderizar=lambda c: [b"x"], executar=executar).ler_pdf(
            tmp_path / "m.pdf"
        )


def test_pdf_ilegivel(tmp_path: Path) -> None:
    arquivo = tmp_path / "ruim.pdf"
    arquivo.write_bytes(b"isto nao e um pdf")
    with pytest.raises(OcrFalhou, match="PDF"):
        renderizar_paginas(arquivo)


def test_ambiente_ocr_comando_padrao_e_docker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("RADAR_OCR_COMANDO", raising=False)
    monkeypatch.setenv("RADAR_DATABASE_URL", URL)
    assert carregar_ambiente(tmp_path / "nao-existe.env").ocr_comando == "tesseract"
    monkeypatch.setenv("RADAR_OCR_COMANDO", "docker run --rm -i radar-ocr tesseract")
    assert carregar_ambiente(tmp_path / "nao-existe.env").ocr_comando.startswith("docker run")


def test_texto_ocr_junta_paginas() -> None:
    assert TextoOcr(("a", "b"), None).texto == "a\n\nb"


def test_comando_bloqueado_pelo_windows(tmp_path: Path) -> None:
    def executar(*a, **k):  # type: ignore[no-untyped-def]
        raise PermissionError(13, "Controle de Aplicativo bloqueou o arquivo")

    with pytest.raises(OcrFalhou, match="RADAR_OCR_COMANDO.*docker|docker.*RADAR_OCR_COMANDO"):
        OcrTesseract(["tesseract"], renderizar=lambda c: [b"x"], executar=executar).ler_pdf(
            tmp_path / "m.pdf"
        )


def test_renderizar_paginas_devolve_png(tmp_path: Path) -> None:
    from PIL import Image

    arquivo = tmp_path / "p.pdf"
    Image.new("RGB", (40, 40), "white").save(arquivo, "PDF")
    paginas = renderizar_paginas(arquivo, dpi=72)
    assert len(paginas) == 1
    assert paginas[0].startswith(b"\x89PNG\r\n\x1a\n")


def test_dividir_comando() -> None:
    assert dividir_comando("tesseract") == ["tesseract"]
    assert dividir_comando("docker run --rm -i radar-ocr tesseract") == [
        "docker", "run", "--rm", "-i", "radar-ocr", "tesseract",
    ]  # fmt: skip
    assert dividir_comando('"C:\\Program Files\\Tesseract-OCR\\tesseract.exe"') == [
        "C:\\Program Files\\Tesseract-OCR\\tesseract.exe"
    ]


@pytest.mark.parametrize("texto", ["", "   "])
def test_dividir_comando_vazio(texto: str) -> None:
    with pytest.raises(OcrFalhou, match="RADAR_OCR_COMANDO"):
        dividir_comando(texto)
