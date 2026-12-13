from collections.abc import Collection
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import (
    anotacoes_de_todos,
    anotacoes_do_imovel,
    codigos_de_edital_visitados,
    dados_dos_editais,
    fotos_da_ultima_visita,
    historico_do_imovel,
    imoveis_ativos,
    imoveis_fora_da_lista,
    imovel_existe,
    marcas_do_usuario,
    status_matriculas,
    ultima_versao,
    ultimas_mudancas,
    ultimas_verificacoes,
)
from radar.core.achados import Achado, Informativo, ResultadoRegra, combinar
from radar.core.anotacoes import Anotacao, achado_ocupacao, desconto_real
from radar.core.configuracao import Configuracao
from radar.core.documentos import StatusDocumento
from radar.core.edital import DadosEdital, leilao_encerrado
from radar.core.estado import EstadoImovel, StatusVisita, Verificacao, decidir_estado
from radar.core.fila import pode_entrar_na_fila, verificacao_antiga
from radar.core.funil import ResultadoEtapa1, aplicar_etapa1
from radar.core.historico import RegistroHistorico
from radar.core.imovel import Modalidade
from radar.core.pendencias import motivos_de_interesse, pendencias
from radar.core.regras import Regra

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
    # Código do edital que `edital` veio (None sem edital).
    codigo_edital: str | None = None
    # O que o usuário anotou: acompanhar, valor de mercado (e o desconto real que ele gera) e o
    # achado de ocupação da anotação mais recente que marcou algo.
    acompanhado: bool = False
    valor_mercado: Decimal | None = None
    desconto_real: Decimal | None = None
    achado_ocupacao: Achado | None = None

    @property
    def achados_da_visita(self) -> tuple[Achado, ...]:
        return self.verificacao.achados if self.verificacao is not None else ()

    @property
    def achados_do_usuario(self) -> tuple[Achado, ...]:
        return (self.achado_ocupacao,) if self.achado_ocupacao is not None else ()

    @property
    def achados(self) -> dict[Regra, Achado]:
        """Etapa 1, visita e anotações, combinados: por regra, o achado mais grave."""
        return combinar(
            (*self.resultado.achados, *self.achados_da_visita, *self.achados_do_usuario)
        )

    @property
    def pode_verificar(self) -> bool:
        """O pedido de "verificar de novo" só vale para quem a fila visita (mesma regra)."""
        return pode_entrar_na_fila(
            passou=self.resultado.passou,
            ativo=self.estado is not EstadoImovel.SAIU_DA_LISTA,
            link=self.resultado.imovel.link,
        )

    def _acharam(self) -> list[Achado]:
        """Achados combinados que acharam problema, na ordem das regras.

        Combinar fica com o mais grave: uma anotação "desocupado" nunca apaga o "ocupado" de uma
        fonte (R6); a anotação fica ao lado, nos achados do detalhe.
        """
        achados = self.achados
        return [
            achados[regra]
            for regra in Regra
            if regra in achados and achados[regra].resultado is ResultadoRegra.ACHOU
        ]

    def red_flags(self, ligadas: AbstractSet[Regra]) -> tuple[Achado, ...]:
        """Regras ligadas que acharam problema (etapa 1, visita e anotações), com fonte e nota."""
        return tuple(a for a in self._acharam() if a.regra in ligadas)

    def alertas(self, ligadas: AbstractSet[Regra]) -> tuple[Regra, ...]:
        """Regras desligadas que acharam problema: avisam, mas não reprovam (spec 8.3)."""
        return tuple(a.regra for a in self._acharam() if a.regra not in ligadas)


def _dados_do_edital_vigente(
    modalidade: Modalidade,
    por_codigo: dict[str, dict[str, Any]] | None,
    foi_visitado: bool,
    codigo_visitado: str | None,
) -> tuple[str, dict[str, Any]] | None:
    """O código e os dados do edital que vale hoje para o imóvel, ou None.

    Só vale em modalidade de leilão. Com visita `ok`, só o edital do código lido na última visita
    (um leilão novo não herda as datas do antigo); sem visita, o último edital baixado.
    """
    if not por_codigo or modalidade not in MODALIDADES_DE_LEILAO:
        return None
    if not foi_visitado:
        return list(por_codigo.items())[-1]
    if codigo_visitado is None or codigo_visitado not in por_codigo:
        return None
    return codigo_visitado, por_codigo[codigo_visitado]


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
    anotacoes = anotacoes_de_todos(sessao)
    marcas = marcas_do_usuario(sessao)
    avaliados: list[ImovelAvaliado] = []
    for resultado in resultados:
        numero = resultado.imovel.numero
        verificacao = verificacoes.get(numero)
        ocupacao = achado_ocupacao(anotacoes.get(numero, []))
        estado = decidir_estado(
            resultado,
            numero in fora,
            verificacao,
            configuracao.regras,
            achados_extra=(ocupacao,) if ocupacao is not None else (),
        )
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
        codigo, dados = guardado if guardado is not None else (None, None)
        edital = DadosEdital.de_json(dados) if dados is not None else None
        if edital is not None and numero not in fora and leilao_encerrado(edital, agora):
            resultado = replace(
                resultado, informativos=(*resultado.informativos, Informativo.LEILAO_ENCERRADO)
            )
        acompanhado, valor_mercado = marcas.get(numero, (False, None))
        avaliados.append(
            ImovelAvaliado(
                resultado,
                estado,
                verificacao,
                antiga,
                mudou,
                matriculas.get(numero),
                edital,
                codigo,
                acompanhado,
                valor_mercado,
                desconto_real(resultado.imovel.preco, valor_mercado),
                ocupacao,
            )
        )
    return avaliados


@dataclass(frozen=True)
class DetalheImovel:
    avaliado: ImovelAvaliado
    historico: list[RegistroHistorico]
    anotacoes: list[Anotacao]
    pendencias: tuple[str, ...]
    motivos_de_interesse: tuple[str, ...]
    achados: dict[Regra, Achado]
    fotos: tuple[str, ...]
    codigo_edital: str | None


def detalhar_imovel(
    sessao: Session, configuracao: Configuracao, numero: str, agora: datetime
) -> DetalheImovel | None:
    """Tudo o que a página mostra de um imóvel, inclusive de quem saiu da lista; None se o
    número não é de nenhum imóvel coletado."""
    if not imovel_existe(sessao, numero):
        return None
    avaliados = avaliar_com_estado(sessao, configuracao, agora, [numero])
    if not avaliados:
        return None
    [avaliado] = avaliados
    resultado = avaliado.resultado
    interessa = resultado.passou and avaliado.estado is not EstadoImovel.SAIU_DA_LISTA
    return DetalheImovel(
        avaliado=avaliado,
        historico=historico_do_imovel(sessao, numero),
        anotacoes=anotacoes_do_imovel(sessao, numero),
        # A ocupação combinada: "desocupado" anotado não tira a pendência se uma fonte diz ocupado.
        pendencias=pendencias(avaliado.achados.get(Regra.OCUPADO), avaliado.valor_mercado),
        motivos_de_interesse=motivos_de_interesse(resultado) if interessa else (),
        achados=avaliado.achados,
        fotos=fotos_da_ultima_visita(sessao, numero),
        codigo_edital=avaliado.codigo_edital,
    )
