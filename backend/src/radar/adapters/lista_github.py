"""A lista da Caixa pela cópia pública de xnetinho/caixa-imoveis no GitHub.

A cópia traz o mesmo arquivo da Caixa, um por estado, em Latin-1. Ler daqui não acessa a Caixa. É
de terceiro e pode parar: quem avisa é a regra da lista parada (`core/coleta.py`).
"""

import httpx

from radar.adapters.download_caixa import ErroDownload


def url_lista_github(uf: str) -> str:
    return f"https://raw.githubusercontent.com/xnetinho/caixa-imoveis/master/data/{uf}/imoveis.csv"


def baixar_lista_github(cliente: httpx.Client, uf: str) -> bytes:
    """Devolve o CSV do estado em Latin-1, como o da Caixa."""
    try:
        resposta = cliente.get(url_lista_github(uf))
    except httpx.HTTPError as erro:
        raise ErroDownload(f"Não consegui baixar a lista do GitHub: {erro}") from erro
    if resposta.status_code != 200:
        raise ErroDownload(
            f"O GitHub respondeu com status {resposta.status_code} em vez de entregar a lista.",
            status_http=resposta.status_code,
        )
    try:
        texto = resposta.content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return resposta.content  # Latin-1, como a Caixa publica: o caso de hoje
    try:
        # Se a cópia passar a sair em UTF-8, o leitor (Latin-1) estragaria os acentos em silêncio.
        return texto.encode("iso-8859-1")
    except UnicodeEncodeError as erro:
        raise ErroDownload(
            "A lista do GitHub veio com acentos que não consigo ler; nada foi alterado.",
            status_http=resposta.status_code,
        ) from erro
