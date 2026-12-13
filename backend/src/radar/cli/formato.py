from datetime import datetime

from radar.core.coleta import ResultadoColeta
from radar.core.formato import formatar_percentual, formatar_reais

ROTULO_RESULTADO: dict[ResultadoColeta, str] = {
    ResultadoColeta.NOVA_VERSAO: "nova versão",
    ResultadoColeta.SEM_MUDANCA: "sem mudança",
    ResultadoColeta.FALHA: "falha",
}


def formatar_horario(momento: datetime) -> str:
    return momento.astimezone().strftime("%d/%m/%Y %H:%M")


__all__ = ["ROTULO_RESULTADO", "formatar_horario", "formatar_percentual", "formatar_reais"]
