from dataclasses import dataclass

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import imoveis_ativos, ultima_versao
from radar.core.configuracao import Configuracao
from radar.core.funil import ResultadoEtapa1, aplicar_etapa1


@dataclass(frozen=True)
class Avaliacao:
    resultados: list[ResultadoEtapa1]
    data_geracao: str | None


def avaliar_ativos(sessao: Session, configuracao: Configuracao) -> Avaliacao | None:
    versao = ultima_versao(sessao)
    if versao is None:
        return None
    ativos = imoveis_ativos(sessao)
    imoveis = [ativos[numero] for numero in sorted(ativos)]
    resultados = aplicar_etapa1(
        imoveis, configuracao.preferencias, configuracao.custos, configuracao.regras
    )
    return Avaliacao(resultados=resultados, data_geracao=versao.data_geracao)
