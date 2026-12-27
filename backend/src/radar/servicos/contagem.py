"""A contagem do ícone, guardada na memória da API até algum dado mudar.

O ícone pergunta a cada 30 minutos, e cada conta lê a lista inteira: com o banco no Neon, isso
gastaria boa parte do tráfego grátis do mês.
"""

from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import assinatura_dos_dados
from radar.core.ciclo import dia_local

# Leilão que encerra e verificação que envelhece mudam a conta sem mudar o banco.
VALIDADE = timedelta(hours=6)


class ContagemGuardada[T]:
    def __init__(self) -> None:
        self._guardada: tuple[str, datetime, T] | None = None

    def obter(self, sessao: Session, agora: datetime, calcular: Callable[[], T]) -> T:
        # Lida antes da conta: uma escrita no meio muda a assinatura da próxima pergunta.
        assinatura = assinatura_dos_dados(sessao)
        if self._guardada is not None:
            antes, quando, valor = self._guardada
            if (
                antes == assinatura
                and agora - quando < VALIDADE
                and dia_local(agora) == dia_local(quando)
            ):
                return valor
        valor = calcular()
        self._guardada = (assinatura, agora, valor)
        return valor
