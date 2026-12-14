"""Download do CSV de imoveis da Caixa (um estado por arquivo), com gravacao atomica."""

from pathlib import Path

import httpx

CABECALHO_CSV = ";UF;Cidade;"
USER_AGENT = "radar-leiloes/0.1 (projeto pessoal de estudo; triagem de imoveis)"


def url_csv(uf: str) -> str:
    return f"https://venda-imoveis.caixa.gov.br/listaweb/Lista_imoveis_{uf}.csv"


class ErroDownload(Exception):
    """Falha ao baixar o CSV; a mensagem ja esta pronta para o usuario."""

    def __init__(self, mensagem: str, status_http: int | None = None) -> None:
        super().__init__(mensagem)
        self.status_http = status_http


def criar_cliente(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=30.0,
        follow_redirects=False,
        transport=transport,
    )


def baixar_csv_caixa(cliente: httpx.Client, destino: Path, url: str) -> Path:
    try:
        resposta = cliente.get(url)
    except httpx.HTTPError as erro:
        raise ErroDownload(f"Não consegui baixar o CSV da Caixa: {erro}") from erro

    if 300 <= resposta.status_code < 400:
        raise ErroDownload(
            f"A Caixa respondeu com status {resposta.status_code} (redirecionamento), "
            "provavelmente o bloqueio anti-robô. Tente de novo mais tarde; se já tem um CSV "
            "salvo, use `uv run python -m radar coletar --arquivo <caminho>`.",
            status_http=resposta.status_code,
        )
    if resposta.status_code != 200:
        raise ErroDownload(
            f"A Caixa respondeu com status {resposta.status_code} em vez de entregar o CSV.",
            status_http=resposta.status_code,
        )
    if resposta.content.lstrip().startswith(b"<"):
        raise ErroDownload(
            "A Caixa devolveu uma página em vez do CSV (possível bloqueio anti-robô).",
            status_http=resposta.status_code,
        )
    if not resposta.content.strip() or CABECALHO_CSV not in resposta.content[:2048].decode(
        "iso-8859-1"
    ):
        raise ErroDownload(
            "A Caixa devolveu algo que não parece o CSV de imóveis; nada foi gravado.",
            status_http=resposta.status_code,
        )

    temporario = destino.with_suffix(".csv.tmp")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario.write_bytes(resposta.content)
        temporario.replace(destino)
    except OSError as erro:
        temporario.unlink(missing_ok=True)
        raise ErroDownload(f"Não consegui gravar o CSV em {destino}: {erro}") from erro
    return destino
