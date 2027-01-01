"""Pede as páginas públicas do Mega Leilões. Um bloqueio nunca é contornado: quem chama para."""

from urllib.parse import urlsplit

import httpx

from radar.adapters.mega.leitor import HOST_MEGA

URL_LISTA = f"https://{HOST_MEGA}/vendedores/santander"
# Redirecionamento inesperado, "proibido" e "pedidos demais": o site não quer ser lido agora.
STATUS_DE_BLOQUEIO = frozenset({*range(300, 400), 403, 429})


class ErroMega(Exception):
    """O site não entregou a página; a mensagem já é para o usuário."""

    def __init__(self, mensagem: str, status_http: int | None = None) -> None:
        super().__init__(mensagem)
        self.status_http = status_http


class BloqueioMega(ErroMega):
    """O site recusou o acesso: a rodada para e não tenta de novo no mesmo dia."""


def url_da_lista(pagina: int) -> str:
    return URL_LISTA if pagina == 1 else f"{URL_LISTA}?pagina={pagina}"


def baixar_pagina(cliente: httpx.Client, url: str) -> str:
    partes = urlsplit(url)
    if partes.scheme != "https" or partes.hostname != HOST_MEGA:
        raise ValueError("endereço fora do site do Mega Leilões")
    try:
        resposta = cliente.get(url)
    except httpx.HTTPError as erro:
        raise ErroMega(f"não consegui abrir a página do Mega: {type(erro).__name__}") from erro
    status = resposta.status_code
    if status in STATUS_DE_BLOQUEIO:
        raise BloqueioMega(f"o Mega recusou o acesso (status {status})", status)
    if status != 200:
        raise ErroMega(f"o Mega respondeu com status {status}", status)
    return resposta.text
