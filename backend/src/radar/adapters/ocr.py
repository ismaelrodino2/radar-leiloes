import io
import shlex
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

import pypdfium2

from radar.core.analise import TextoOcr

TIMEOUT_POR_PAGINA_S = 120
_COLUNAS_TSV = 12


class OcrFalhou(Exception):
    """O OCR não rodou ou não leu o PDF; a mensagem já é para o usuário."""


def dividir_comando(texto: str) -> list[str]:
    """Divide RADAR_OCR_COMANDO em argumentos, sem tratar a barra invertida do Windows."""
    partes = [
        p[1:-1] if len(p) >= 2 and p[0] == p[-1] == '"' else p
        for p in shlex.split(texto, posix=False)
    ]
    if not partes:
        raise OcrFalhou("RADAR_OCR_COMANDO está vazio. Use, por exemplo, tesseract.")
    return partes


def renderizar_paginas(caminho: Path, dpi: int = 300) -> list[bytes]:
    """Uma imagem PNG por página do PDF."""
    try:
        pdf = pypdfium2.PdfDocument(str(caminho))
    except (pypdfium2.PdfiumError, OSError) as erro:
        raise OcrFalhou(f"PDF ilegível ({caminho.name}): {erro}") from erro
    try:
        paginas: list[bytes] = []
        for pagina in pdf:
            imagem = pagina.render(scale=dpi / 72).to_pil()
            buffer = io.BytesIO()
            imagem.save(buffer, format="PNG")
            paginas.append(buffer.getvalue())
        return paginas
    except pypdfium2.PdfiumError as erro:
        raise OcrFalhou(f"PDF ilegível ({caminho.name}): {erro}") from erro
    finally:
        pdf.close()


def _ler_tsv(tsv: str) -> tuple[str, list[float]]:
    """Texto da página e a confiança de cada palavra. Linhas do mesmo parágrafo ficam separadas
    por uma quebra; outro parágrafo ou bloco começa depois de uma linha em branco (como os atos
    da matrícula)."""
    linhas: dict[tuple[str, str, str], list[str]] = {}
    confiancas: list[float] = []
    for bruta in tsv.splitlines()[1:]:
        colunas = bruta.split("\t", _COLUNAS_TSV - 1)
        if len(colunas) < _COLUNAS_TSV:
            continue
        palavra = colunas[11].strip()
        try:
            conf = float(colunas[10])
        except ValueError:
            continue
        if conf < 0 or not palavra:
            continue
        confiancas.append(conf)
        linhas.setdefault((colunas[2], colunas[3], colunas[4]), []).append(palavra)
    partes: list[str] = []
    anterior: tuple[str, str] | None = None
    for (bloco, paragrafo, _), palavras in linhas.items():
        if anterior is not None:
            partes.append("\n" if anterior == (bloco, paragrafo) else "\n\n")
        partes.append(" ".join(palavras))
        anterior = (bloco, paragrafo)
    return "".join(partes), confiancas


class OcrTesseract:
    def __init__(
        self,
        comando: Sequence[str],
        renderizar: Callable[[Path], list[bytes]] = renderizar_paginas,
        executar: Callable[..., subprocess.CompletedProcess[bytes]] = subprocess.run,
    ) -> None:
        self._comando = list(comando)
        self._renderizar = renderizar
        self._executar = executar

    def ler_pdf(self, caminho: Path) -> TextoOcr:
        paginas: list[str] = []
        confiancas: list[float] = []
        for imagem in self._renderizar(caminho):
            tsv = self._rodar(imagem)
            texto, conf = _ler_tsv(tsv)
            paginas.append(texto)
            confiancas.extend(conf)
        media = sum(confiancas) / len(confiancas) if confiancas else None
        return TextoOcr(tuple(paginas), media)

    def _rodar(self, imagem: bytes) -> str:
        cmd = [*self._comando, "stdin", "stdout", "-l", "por", "tsv"]
        try:
            r = self._executar(
                cmd,
                input=imagem,
                capture_output=True,
                check=False,
                timeout=TIMEOUT_POR_PAGINA_S,
            )
        except FileNotFoundError as erro:
            raise OcrFalhou(
                f"Comando do OCR não encontrado ({self._comando[0]}). "
                "Instale o Tesseract ou ajuste RADAR_OCR_COMANDO."
            ) from erro
        except OSError as erro:
            raise OcrFalhou(
                f"Não foi possível rodar o comando do OCR ({self._comando[0]}): {erro}. "
                "O Windows pode ter bloqueado o programa; ajuste RADAR_OCR_COMANDO "
                "ou use a alternativa com docker (docker/ocr)."
            ) from erro
        except subprocess.TimeoutExpired as erro:
            raise OcrFalhou(f"O OCR passou de {TIMEOUT_POR_PAGINA_S} s numa página.") from erro
        if r.returncode != 0:
            detalhe = r.stderr.decode("utf-8", errors="replace").strip()
            raise OcrFalhou(f"O OCR falhou (código {r.returncode}): {detalhe}")
        return r.stdout.decode("utf-8", errors="replace")
