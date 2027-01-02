from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from radar.adapters.banco.repositorio import (
    anotacoes_de_todos,
    anotacoes_do_imovel,
    codigos_de_edital_visitados,
    dados_dos_editais,
    documentos_para_analise,
    fotos_da_ultima_visita,
    historico_do_imovel,
    imoveis_ativos,
    imoveis_fora_da_lista,
    lugares_evitados,
    marcas_do_usuario,
    medicoes_com_endereco,
    status_matriculas,
    ultima_versao,
    ultimas_analises,
    ultimas_analises_de_edital,
    ultimas_mudancas,
    ultimas_verificacoes,
)
from radar.core.achados import Achado, Informativo
from radar.core.achados_ia import (
    achados_da_matricula,
    achados_do_edital,
    achados_ia_que_contam,
    data_certidao_conferida,
)
from radar.core.analise import AnaliseEdital, AnaliseMatricula, RegistroAnalise
from radar.core.anotacoes import Anotacao, achado_ocupacao, desconto_real
from radar.core.avaliado import ImovelAvaliado as ImovelAvaliado
from radar.core.configuracao import Configuracao
from radar.core.documentos import TipoDocumento
from radar.core.edital import DadosEdital, leilao_encerrado
from radar.core.estado import EstadoImovel, StatusVisita, decidir_estado
from radar.core.fila import verificacao_antiga
from radar.core.funil import ResultadoEtapa1, aplicar_etapa1
from radar.core.historico import RegistroHistorico
from radar.core.imovel import Imovel, Modalidade
from radar.core.lote import lote_encerrado
from radar.core.pendencias import motivos_de_interesse, pendencias
from radar.core.regras import Regra
from radar.core.regras_localizacao import DadosLocalizacao
from radar.servicos.localizacao import hash_endereco

# Só nessas modalidades há leilão com data: em venda direta o edital velho não diz nada.
MODALIDADES_DE_LEILAO = frozenset({Modalidade.LEILAO_SFI, Modalidade.LICITACAO_ABERTA})


@dataclass(frozen=True)
class Avaliacao:
    resultados: list[ResultadoEtapa1]
    data_geracao: str | None


def dados_de_localizacao(
    sessao: Session,
    configuracao: Configuracao,
    imoveis: Sequence[Imovel],
    numeros: Collection[str] | None = None,
) -> DadosLocalizacao:
    """Medições dos `imoveis`, lugares evitados e os parâmetros da nota.

    Medição de outro endereço (a Caixa corrigiu o endereço depois da medição) não vale: o imóvel
    fica sem nota até o `localizar` medir de novo. `numeros` restringe o que se lê do banco.
    """
    gravadas = medicoes_com_endereco(sessao, numeros)
    validas = {
        i.numero: gravadas[i.numero][1]
        for i in imoveis
        if i.numero in gravadas and gravadas[i.numero][0] == hash_endereco(i)
    }
    return DadosLocalizacao(
        medicoes=validas,
        lugares_evitados=lugares_evitados(sessao),
        parametros=configuracao.localizacao,
    )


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
        dados_de_localizacao(sessao, configuracao, imoveis),
    )
    return Avaliacao(resultados=resultados, data_geracao=versao.data_geracao)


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


@dataclass(frozen=True)
class _LidoPorIa:
    achados: tuple[Achado, ...] = ()
    informativos: tuple[Informativo, ...] = ()
    analise_matricula: AnaliseMatricula | None = None
    # Só quando aparece no texto lido.
    data_certidao: date | None = None


def _lido_por_ia(
    numero: str, matricula: RegistroAnalise | None, edital: RegistroAnalise | None
) -> _LidoPorIa:
    """Os achados das análises que valem (matrícula atual, edital vigente), já conferidos contra
    o texto do documento."""
    achados: list[Achado] = []
    informativos: tuple[Informativo, ...] = ()
    analise_matricula = None
    data_certidao = None
    if matricula is not None and isinstance(matricula.analise, AnaliseMatricula):
        analise_matricula = matricula.analise
        texto = matricula.texto or ""
        da_matricula, informativos = achados_da_matricula(analise_matricula, texto)
        achados.extend(da_matricula)
        data_certidao = data_certidao_conferida(analise_matricula, texto)
    if edital is not None and isinstance(edital.analise, AnaliseEdital):
        achados.extend(achados_do_edital(edital.analise, edital.texto or "", numero))
    return _LidoPorIa(tuple(achados), informativos, analise_matricula, data_certidao)


def codigos_de_edital_vigente(sessao: Session, imoveis: Iterable[Imovel]) -> dict[str, str]:
    """O código do edital que vale hoje para cada imóvel (mesma regra das datas do leilão)."""
    editais = dados_dos_editais(sessao)
    codigos_visitados = codigos_de_edital_visitados(sessao)
    vigentes: dict[str, str] = {}
    for imovel in imoveis:
        guardado = _dados_do_edital_vigente(
            imovel.modalidade,
            editais.get(imovel.numero),
            imovel.numero in codigos_visitados,
            codigos_visitados.get(imovel.numero),
        )
        if guardado is not None:
            vigentes[imovel.numero] = guardado[0]
    return vigentes


def documentos_que_valem(sessao: Session, numero: str) -> set[int]:
    """Os documentos cuja leitura por IA vale hoje para o imóvel: a matrícula atual e o edital
    vigente (a mesma regra de `avaliar_com_estado`)."""
    imovel = {**imoveis_fora_da_lista(sessao), **imoveis_ativos(sessao)}.get(numero)
    if imovel is None:
        return set()
    vigente = codigos_de_edital_vigente(sessao, [imovel]).get(numero)
    return {
        d.id
        for d in documentos_para_analise(sessao, [numero])
        if d.tipo is TipoDocumento.MATRICULA or (d.codigo is not None and d.codigo == vigente)
    }


def avaliar_com_estado(
    sessao: Session,
    configuracao: Configuracao,
    agora: datetime,
    numeros: Collection[str] | None = None,
) -> list[ImovelAvaliado]:
    """Etapa 1 mais o estado de cada imóvel, inclusive de quem saiu da lista.

    `numeros` restringe a avaliação, e o que se lê do banco, a esses imóveis. Sem coleta, devolve
    lista vazia.
    """
    avaliados = avaliar_sem_marcas(sessao, configuracao, agora, numeros)
    return com_marcas(avaliados, marcas_do_usuario(sessao, numeros))


def com_marcas(
    avaliados: Iterable[ImovelAvaliado], marcas: Mapping[str, tuple[bool, Decimal | None]]
) -> list[ImovelAvaliado]:
    """Põe o que o usuário marcou (acompanhar e valor de mercado), que não muda o estado."""
    return [
        a
        if (marca := marcas.get(a.resultado.imovel.numero)) is None
        else replace(
            a,
            acompanhado=marca[0],
            valor_mercado=marca[1],
            desconto_real=desconto_real(a.resultado.imovel.preco, marca[1]),
        )
        for a in avaliados
    ]


def avaliar_sem_marcas(
    sessao: Session,
    configuracao: Configuracao,
    agora: datetime,
    numeros: Collection[str] | None = None,
) -> list[ImovelAvaliado]:
    """`avaliar_com_estado` antes das marcas do usuário.

    O que depende de `agora` aqui precisa estar em `avaliacoes_guardadas.proxima_mudanca`.
    """
    if ultima_versao(sessao) is None:
        return []
    fora = imoveis_fora_da_lista(sessao, numeros)
    todos = {**fora, **imoveis_ativos(sessao, numeros=numeros)}
    escolhidos = [todos[n] for n in sorted(todos)]
    matriculas = status_matriculas(sessao, numeros)
    editais = dados_dos_editais(sessao, numeros)
    codigos_visitados = codigos_de_edital_visitados(sessao, numeros)
    resultados = aplicar_etapa1(
        escolhidos,
        configuracao.preferencias,
        configuracao.custos,
        configuracao.regras,
        matriculas,
        dados_de_localizacao(sessao, configuracao, escolhidos, numeros),
    )
    verificacoes = ultimas_verificacoes(sessao, numeros)
    mudancas = ultimas_mudancas(sessao, numeros)
    anotacoes = anotacoes_de_todos(sessao, numeros)
    analises = ultimas_analises(sessao, numeros)
    analises_de_edital = ultimas_analises_de_edital(sessao, numeros)
    avaliados: list[ImovelAvaliado] = []
    for resultado in resultados:
        numero = resultado.imovel.numero
        verificacao = verificacoes.get(numero)
        ocupacao = achado_ocupacao(anotacoes.get(numero, []))
        guardado = _dados_do_edital_vigente(
            resultado.imovel.modalidade,
            editais.get(numero),
            numero in codigos_visitados,
            codigos_visitados.get(numero),
        )
        codigo, dados = guardado if guardado is not None else (None, None)
        # A leitura por IA do edital só vale para o edital vigente (como as datas do leilão).
        edital_lido = analises_de_edital.get(numero, {}).get(codigo) if codigo else None
        ia = _lido_por_ia(
            numero, analises.get(numero, {}).get(TipoDocumento.MATRICULA), edital_lido
        )
        if ia.informativos:
            resultado = replace(resultado, informativos=(*resultado.informativos, *ia.informativos))
        estado = decidir_estado(
            resultado,
            numero in fora,
            verificacao,
            configuracao.regras,
            achados_extra=(
                *achados_ia_que_contam(ia.achados, ocupacao),
                *((ocupacao,) if ocupacao is not None else ()),
            ),
        )
        antiga = verificacao is not None and verificacao_antiga(verificacao.visitada_em, agora)
        mudou = numero in mudancas and (
            verificacao is not None
            and verificacao.status is StatusVisita.OK
            and mudancas[numero] > verificacao.visitada_em
        )
        edital = DadosEdital.de_json(dados) if dados is not None else None
        encerrado = (edital is not None and leilao_encerrado(edital, agora)) or lote_encerrado(
            resultado.imovel.lote, agora
        )
        if encerrado and numero not in fora:
            resultado = replace(
                resultado, informativos=(*resultado.informativos, Informativo.LEILAO_ENCERRADO)
            )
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
                achado_ocupacao=ocupacao,
                achados_ia=ia.achados,
                data_certidao=ia.data_certidao,
                analisada_por=ia.analise_matricula.modelo if ia.analise_matricula else None,
                confianca=ia.analise_matricula.confianca if ia.analise_matricula else None,
                motivos_confianca=(
                    ia.analise_matricula.motivos_confianca if ia.analise_matricula else ()
                ),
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
    sessao: Session,
    configuracao: Configuracao,
    numero: str,
    agora: datetime,
    avaliado: ImovelAvaliado | None = None,
) -> DetalheImovel | None:
    """Tudo o que a página mostra de um imóvel, inclusive de quem saiu da lista; None se o
    número não é de nenhum imóvel coletado. `avaliado` evita avaliar de novo quem já foi."""
    if avaliado is None:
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
        # A ocupação combinada: "desocupado" anotado não tira a pendência se uma fonte diz ocupado;
        # só a anotação a tira (nunca a leitura por IA).
        pendencias=pendencias(avaliado.achados.get(Regra.OCUPADO), avaliado.valor_mercado),
        motivos_de_interesse=motivos_de_interesse(resultado) if interessa else (),
        achados=avaliado.achados,
        fotos=fotos_da_ultima_visita(sessao, numero),
        codigo_edital=avaliado.codigo_edital,
    )
