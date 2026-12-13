from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import (
    codigos_de_edital_visitados,
    dados_dos_editais,
    imoveis_ativos,
    imoveis_fora_da_lista,
    status_matriculas,
    ultima_versao,
    ultimas_mudancas,
    ultimas_verificacoes,
)
from radar.core.achados import Achado, Informativo
from radar.core.configuracao import Configuracao
from radar.core.documentos import StatusDocumento
from radar.core.edital import DadosEdital, leilao_encerrado
from radar.core.estado import EstadoImovel, StatusVisita, Verificacao, decidir_estado
from radar.core.fila import verificacao_antiga
from radar.core.funil import ResultadoEtapa1, aplicar_etapa1
from radar.core.imovel import Modalidade

# Só nessas modalidades há leilão com data: em venda direta o edital velho não diz nada.
MODALIDADES_DE_LEILAO = frozenset({Modalidade.LEILAO_SFI, Modalidade.LICITACAO_ABERTA})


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
    # Último download da matrícula (None: nunca tentado) e dados lidos do edital baixado.
    status_matricula: StatusDocumento | None = None
    edital: DadosEdital | None = None

    @property
    def achados_da_visita(self) -> tuple[Achado, ...]:
        return self.verificacao.achados if self.verificacao is not None else ()


def _dados_do_edital_vigente(
    modalidade: Modalidade,
    por_codigo: dict[str, dict[str, Any]] | None,
    foi_visitado: bool,
    codigo_visitado: str | None,
) -> dict[str, Any] | None:
    """Os dados do edital que vale hoje para o imóvel, ou None.

    Só vale em modalidade de leilão. Com visita `ok`, só o edital do código lido na última visita
    (um leilão novo não herda as datas do antigo); sem visita, o último edital baixado.
    """
    if not por_codigo or modalidade not in MODALIDADES_DE_LEILAO:
        return None
    if not foi_visitado:
        return list(por_codigo.values())[-1]
    return por_codigo.get(codigo_visitado) if codigo_visitado is not None else None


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
    matriculas = status_matriculas(sessao)
    editais = dados_dos_editais(sessao)
    codigos_visitados = codigos_de_edital_visitados(sessao)
    resultados = aplicar_etapa1(
        escolhidos,
        configuracao.preferencias,
        configuracao.custos,
        configuracao.regras,
        matriculas,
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
        guardado = _dados_do_edital_vigente(
            resultado.imovel.modalidade,
            editais.get(numero),
            numero in codigos_visitados,
            codigos_visitados.get(numero),
        )
        edital = DadosEdital.de_json(guardado) if guardado is not None else None
        if edital is not None and numero not in fora and leilao_encerrado(edital, agora):
            resultado = replace(
                resultado, informativos=(*resultado.informativos, Informativo.LEILAO_ENCERRADO)
            )
        avaliados.append(
            ImovelAvaliado(
                resultado, estado, verificacao, antiga, mudou, matriculas.get(numero), edital
            )
        )
    return avaliados
