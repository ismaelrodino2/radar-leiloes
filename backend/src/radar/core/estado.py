from enum import StrEnum

from radar.core.funil import ResultadoEtapa1


class EstadoImovel(StrEnum):
    FORA_DO_FUNIL = "fora_do_funil"
    CABE_NO_CAIXA = "cabe_no_caixa"
    VERIFICADO = "verificado"
    RED_FLAG = "red_flag"
    NAO_VERIFICADO = "nao_verificado"
    SAIU_DA_LISTA = "saiu_da_lista"


def estado_etapa1(resultado: ResultadoEtapa1, saiu_da_lista: bool) -> EstadoImovel:
    if saiu_da_lista:
        return EstadoImovel.SAIU_DA_LISTA
    return EstadoImovel.CABE_NO_CAIXA if resultado.passou else EstadoImovel.FORA_DO_FUNIL


class StatusVisita(StrEnum):
    OK = "ok"
    DESAFIO = "desafio"
    ERRO = "erro"
