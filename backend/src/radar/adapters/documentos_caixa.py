"""Download de PDFs da Caixa (matrícula e edital), com validação e gravação atômica."""

from pathlib import Path

import httpx

from radar.adapters.download_caixa import ErroDownload

LIMITE_BYTES = 30 * 1024 * 1024
_MSG_LIMITE = "PDF maior que 30 MB"


class DocumentoIndisponivel(Exception):
    """A Caixa respondeu 404: ela não tem esse arquivo."""


def baixar_pdf(cliente: httpx.Client, url: str, destino: Path) -> int:
    """Grava o PDF em `destino` e devolve o tamanho em bytes."""
    try:
        with cliente.stream("GET", url) as resposta:
            status = resposta.status_code
            if status == 404:
                raise DocumentoIndisponivel(url)
            if 300 <= status < 400:
                raise ErroDownload(
                    f"A Caixa respondeu com status {status} (redirecionamento), "
                    "provavelmente o bloqueio anti-robô.",
                    status_http=status,
                )
            if status != 200:
                raise ErroDownload(f"A Caixa respondeu com status {status}.", status_http=status)
            tamanho = resposta.headers.get("Content-Length", "")
            if tamanho.isdigit() and int(tamanho) > LIMITE_BYTES:
                raise ErroDownload(_MSG_LIMITE, status_http=status)
            corpo = bytearray()
            for pedaco in resposta.iter_bytes():
                corpo.extend(pedaco)
                if len(corpo) > LIMITE_BYTES:
                    raise ErroDownload(_MSG_LIMITE, status_http=status)
    except httpx.HTTPError as erro:
        raise ErroDownload(f"Não consegui baixar o PDF da Caixa: {erro}") from erro

    if not corpo.startswith(b"%PDF"):
        raise ErroDownload("A Caixa devolveu algo que não é um PDF.", status_http=200)

    temporario = destino.with_name(destino.name + ".tmp")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario.write_bytes(corpo)
        temporario.replace(destino)
    except OSError as erro:
        temporario.unlink(missing_ok=True)
        raise ErroDownload(f"Não consegui gravar o PDF em {destino}: {erro}") from erro
    return len(corpo)
