from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import (
    imoveis_ativos,
    imoveis_fora_da_lista,
    status_matriculas,
    ultima_versao,
    ultimas_mudancas,
    ultimas_verificacoes,
)
from radar.core.achados import Achado
from radar.core.configuracao import Configuracao
from radar.core.estado import EstadoImovel, StatusVisita, Verificacao, decidir_estado
from radar.core.fila import verificacao_antiga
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
        imoveis,
        configuracao.preferencias,
        configuracao.custos,
        configuracao.regras,
        status_matriculas(sessao),
    )
    return Avaliacao(resultados=resultados, data_geracao=versao.data_geracao)


@dataclass(frozen=True)
class ImovelAvaliado:
    resultado: ResultadoEtapa1
    estado: EstadoImovel
    verificacao: Verificacao | None
    verificacao_antiga: bool
    # O CSV mudou depois da leitura `ok`: o imóvel voltou para a fila, e o estado ainda é o da
    # página velha.
    dados_mudaram: bool = False

    @property
    def achados_da_visita(self) -> tuple[Achado, ...]:
        return self.verificacao.achados if self.verificacao is not None else ()


def avaliar_com_estado(
    sessao: Session,
    configuracao: Configuracao,
    agora: datetime,
    numeros: Collection[str] | None = None,
) -> list[ImovelAvaliado]:
    """Etapa 1 mais o estado de cada imóvel, inclusive de quem saiu da lista.

    `numeros` restringe a avaliação a esses imóveis. Sem coleta, devolve lista vazia.
    """
    if ultima_versao(sessao) is None:
        return []
    ativos = imoveis_ativos(sessao)
    fora = imoveis_fora_da_lista(sessao)
    todos = {**fora, **ativos}
    escolhidos = [todos[n] for n in sorted(todos) if numeros is None or n in numeros]
    resultados = aplicar_etapa1(
        escolhidos,
        configuracao.preferencias,
        configuracao.custos,
        configuracao.regras,
        status_matriculas(sessao),
    )
    verificacoes = ultimas_verificacoes(sessao)
    mudancas = ultimas_mudancas(sessao)
    avaliados: list[ImovelAvaliado] = []
    for resultado in resultados:
        numero = resultado.imovel.numero
        verificacao = verificacoes.get(numero)
        estado = decidir_estado(resultado, numero in fora, verificacao, configuracao.regras)
        antiga = verificacao is not None and verificacao_antiga(verificacao.visitada_em, agora)
        mudou = numero in mudancas and (
            verificacao is not None
            and verificacao.status is StatusVisita.OK
            and mudancas[numero] > verificacao.visitada_em
        )
        avaliados.append(ImovelAvaliado(resultado, estado, verificacao, antiga, mudou))
    return avaliados
