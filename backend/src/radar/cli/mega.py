"""A leitura do Mega Leilões pela CLI: quem acessa a rede, a pausa e as linhas mostradas."""

import time
from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.download_caixa import criar_cliente
from radar.adapters.mega.cliente import baixar_pagina
from radar.core.coleta import ResultadoColeta
from radar.core.configuracao import Configuracao
from radar.servicos.mega import RelatorioMega, coletar_mega


def dormir(segundos: float) -> None:
    time.sleep(segundos)


def rodar_mega(
    fabrica: sessionmaker[Session],
    configuracao: Configuracao,
    agora: datetime,
    *,
    uma_vez_por_dia: bool = False,
) -> RelatorioMega:
    with criar_cliente() as cliente:
        return coletar_mega(
            fabrica,
            lambda url: baixar_pagina(cliente, url),
            configuracao,
            lambda: agora,
            dormir,
            uma_vez_por_dia=uma_vez_por_dia,
        )


def mega_falhou(relatorio: RelatorioMega) -> bool:
    return any(r.resultado is ResultadoColeta.FALHA for r in relatorio.registros)


def mega_mudou(relatorio: RelatorioMega) -> bool:
    return any(r.entraram or r.alterados or r.sairam for r in relatorio.registros)
