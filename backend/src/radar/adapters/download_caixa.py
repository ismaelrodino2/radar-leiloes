"""Download do CSV de imoveis da Caixa (RS), com gravacao atomica."""

from pathlib import Path

import httpx

URL_CSV_RS = "https://venda-imoveis.caixa.gov.br/listaweb/Lista_imoveis_RS.csv"
USER_AGENT = "radar-leiloes/0.1 (projeto pessoal de estudo; triagem de imoveis)"


class ErroDownload(Exception):
    """Falha ao baixar o CSV; a mensagem ja esta pronta para o usuario."""


def criar_cliente(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=30.0,
        follow_redirects=False,
        transport=transport,
    )


def baixar_csv_caixa(cliente: httpx.Client, destino: Path, url: str = URL_CSV_RS) -> Path:
    try:
        resposta = cliente.get(url)
    except httpx.HTTPError as erro:
        raise ErroDownload(f"Não consegui baixar o CSV da Caixa: {erro}") from erro

    if resposta.status_code != 200:
        raise ErroDownload(
            f"A Caixa respondeu com status {resposta.status_code} em vez de entregar o CSV."
        )
    if resposta.content.lstrip().startswith(b"<"):
        raise ErroDownload(
            "A Caixa devolveu uma página em vez do CSV (possível bloqueio anti-robô)."
        )

    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(".csv.tmp")
    try:
        temporario.write_bytes(resposta.content)
        temporario.replace(destino)
    except OSError as erro:
        temporario.unlink(missing_ok=True)
        raise ErroDownload(f"Não consegui gravar o CSV em {destino}: {erro}") from erro
    return destino
