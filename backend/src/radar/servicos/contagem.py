"""Uma conta guardada na memória da API até algum dado mudar.

O ícone pergunta a cada 30 minutos, e cada conta lê a lista inteira: com o banco no Neon, isso
gastaria boa parte do tráfego grátis do mês.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Lock
from typing import Any

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import assinatura_dos_dados
from radar.core.ciclo import dia_local

# Leilão que encerra e verificação que envelhece mudam a conta sem mudar o banco.
VALIDADE = timedelta(hours=6)


@dataclass(frozen=True)
class _Conta[T]:
    assinatura: str
    entrada: object
    quando: datetime
    vence_em: datetime | None
    valor: T


def _vale(conta: _Conta[Any], assinatura: str, entrada: object, agora: datetime) -> bool:
    return (
        conta.assinatura == assinatura
        and conta.entrada == entrada
        and agora - conta.quando < VALIDADE
        and dia_local(agora) == dia_local(conta.quando)
        and (conta.vence_em is None or agora <= conta.vence_em)
    )


class Guardada[T]:
    """`vence_em`, se dado, diz quando o valor deixa de valer antes da `VALIDADE`."""

    def __init__(
        self,
        assinar: Callable[[Session], str] = assinatura_dos_dados,
        vence_em: Callable[[T, datetime], datetime | None] | None = None,
    ) -> None:
        self._assinar = assinar
        self._vence_em = vence_em
        self._conta: _Conta[T] | None = None
        # A página faz vários pedidos de uma vez: o primeiro faz a conta e os outros a esperam.
        self._trava = Lock()

    def obter(
        self,
        sessao: Session,
        agora: datetime,
        calcular: Callable[[], T],
        entrada: object = None,
    ) -> T:
        with self._trava:
            # Lida antes da conta: uma escrita no meio muda a assinatura da próxima pergunta.
            assinatura = self._assinar(sessao)
            conta = self._conta
            if conta is not None and _vale(conta, assinatura, entrada, agora):
                return conta.valor
            valor = calcular()
            vence_em = self._vence_em(valor, agora) if self._vence_em is not None else None
            self._conta = _Conta(assinatura, entrada, agora, vence_em, valor)
            return valor

    def se_pronta(self, sessao: Session, agora: datetime, entrada: object = None) -> T | None:
        """O valor guardado, se ainda vale; nunca faz a conta nem espera quem a está fazendo."""
        conta = self._conta
        if conta is None or not _vale(conta, self._assinar(sessao), entrada, agora):
            return None
        return conta.valor
