from datetime import datetime
from decimal import Decimal

from radar.core.coleta import ResultadoColeta

ROTULO_RESULTADO: dict[ResultadoColeta, str] = {
    ResultadoColeta.NOVA_VERSAO: "nova versão",
    ResultadoColeta.SEM_MUDANCA: "sem mudança",
    ResultadoColeta.FALHA: "falha",
}


def _numero_br(valor: Decimal) -> str:
    texto = f"{valor:,.2f}"
    return texto.replace(",", "#").replace(".", ",").replace("#", ".")


def formatar_reais(valor: Decimal) -> str:
    texto = _numero_br(abs(valor))
    sinal = "-" if valor < 0 else ""
    return f"{sinal}R$ {texto}"


def formatar_percentual(valor: Decimal) -> str:
    return f"{_numero_br(valor)}%"


def formatar_horario(momento: datetime) -> str:
    return momento.astimezone().strftime("%d/%m/%Y %H:%M")
