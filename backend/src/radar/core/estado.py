from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from radar.core.achados import Achado, ResultadoRegra, combinar
from radar.core.funil import ResultadoEtapa1
from radar.core.regras import ConfiguracaoRegras


class EstadoImovel(StrEnum):
    FORA_DO_FUNIL = "fora_do_funil"
    CABE_NO_CAIXA = "cabe_no_caixa"
    VERIFICADO = "verificado"
    RED_FLAG = "red_flag"
    NAO_VERIFICADO = "nao_verificado"
    SAIU_DA_LISTA = "saiu_da_lista"


class StatusVisita(StrEnum):
    OK = "ok"
    DESAFIO = "desafio"
    ERRO = "erro"


@dataclass(frozen=True)
class Verificacao:
    """O que a visita mais relevante de um imóvel disse (a última `ok`, ou a última de todas)."""

    visitada_em: datetime
    status: StatusVisita
    achados: tuple[Achado, ...]


def estado_etapa1(resultado: ResultadoEtapa1, saiu_da_lista: bool) -> EstadoImovel:
    if saiu_da_lista:
        return EstadoImovel.SAIU_DA_LISTA
    return EstadoImovel.CABE_NO_CAIXA if resultado.passou else EstadoImovel.FORA_DO_FUNIL


def _achou_ligada(achados: Sequence[Achado], regras: ConfiguracaoRegras) -> bool:
    return any(a.resultado is ResultadoRegra.ACHOU and a.regra in regras.ligadas for a in achados)


def decidir_estado(
    etapa1: ResultadoEtapa1,
    saiu_da_lista: bool,
    verificacao: Verificacao | None,
    regras: ConfiguracaoRegras,
    *,
    achados_extra: Sequence[Achado] = (),
) -> EstadoImovel:
    """Quando as regras discordam, vale a mais grave: red flag > não verificado > verificado.

    Só conta regra ligada. Visita que não leu a página (desafio ou erro) é não verificado.
    `achados_extra` (as anotações do usuário e o que a IA leu nos documentos) entram junto: um
    `ACHOU` de regra ligada dá red flag mesmo sem visita ou com visita que não leu a página; sem
    visita, o resto segue a etapa 1.
    """
    if saiu_da_lista or not etapa1.passou:
        return estado_etapa1(etapa1, saiu_da_lista)
    if _achou_ligada(achados_extra, regras):
        return EstadoImovel.RED_FLAG
    if verificacao is None:
        return estado_etapa1(etapa1, saiu_da_lista)
    if verificacao.status is not StatusVisita.OK:
        return EstadoImovel.NAO_VERIFICADO
    combinados = combinar((*etapa1.achados, *verificacao.achados, *achados_extra))
    resultados = {a.resultado for regra, a in combinados.items() if regra in regras.ligadas}
    if ResultadoRegra.ACHOU in resultados:
        return EstadoImovel.RED_FLAG
    if ResultadoRegra.NAO_VERIFICADO in resultados:
        return EstadoImovel.NAO_VERIFICADO
    return EstadoImovel.VERIFICADO
