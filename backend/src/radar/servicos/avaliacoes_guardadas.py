"""A lista avaliada, guardada na memória da API até algum dado mudar.

Cada conta lê a lista inteira: com o banco na nuvem são segundos por tela. A assinatura dos dados,
que é uma consulta pequena, diz se a última conta ainda vale.
"""

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import assinatura_da_avaliacao, marcas_do_usuario
from radar.core.configuracao import Configuracao
from radar.core.fila import VERIFICACAO_ANTIGA
from radar.servicos.avaliacao import ImovelAvaliado, avaliar_sem_marcas, com_marcas
from radar.servicos.contagem import Guardada


def proxima_mudanca(avaliados: Iterable[ImovelAvaliado], agora: datetime) -> datetime | None:
    """Quando a avaliação muda só pelo relógio: um leilão encerra ou uma verificação envelhece."""
    momentos: list[datetime] = []
    for a in avaliados:
        lote, edital = a.resultado.imovel.lote, a.edital
        if lote is not None and lote.leilao_em is not None:
            momentos.append(lote.leilao_em)
        if edital is not None and edital.data_1o_leilao and edital.data_2o_leilao:
            momentos.append(max(edital.data_1o_leilao, edital.data_2o_leilao))
        if a.verificacao is not None:
            momentos.append(a.verificacao.visitada_em + VERIFICACAO_ANTIGA)
    return min((m for m in momentos if m >= agora), default=None)


class AvaliacoesGuardadas:
    def __init__(self) -> None:
        self._guardada: Guardada[list[ImovelAvaliado]] = Guardada(
            assinatura_da_avaliacao, proxima_mudanca
        )

    def avaliar(
        self, sessao: Session, configuracao: Configuracao, agora: datetime
    ) -> list[ImovelAvaliado]:
        """O mesmo que `avaliar_com_estado`, sem refazer a conta à toa."""
        avaliados = self._guardada.obter(
            sessao,
            agora,
            lambda: avaliar_sem_marcas(sessao, configuracao, agora),
            # Ela foi lida antes da assinatura, e pode ter mudado entre as duas leituras.
            entrada=configuracao,
        )
        return com_marcas(avaliados, marcas_do_usuario(sessao))

    def um(
        self, sessao: Session, configuracao: Configuracao, numero: str, agora: datetime
    ) -> ImovelAvaliado | None:
        """O imóvel na lista guardada; `None` se ela não vale mais ou ele não está nela."""
        avaliados = self._guardada.se_pronta(sessao, agora, entrada=configuracao) or ()
        achados = [a for a in avaliados if a.resultado.imovel.numero == numero]
        return next(iter(com_marcas(achados, marcas_do_usuario(sessao, [numero]))), None)
