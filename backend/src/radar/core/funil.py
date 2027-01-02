from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra, combinar
from radar.core.caixa import CaixaNecessario, calcular_caixa_necessario, financiavel
from radar.core.descricao import Descricao, ler_descricao
from radar.core.documentos import StatusDocumento
from radar.core.geocodificacao import chave_cidade
from radar.core.imovel import Imovel, Modalidade
from radar.core.localizacao import AvaliacaoLocalizacao, avaliar_localizacao
from radar.core.lote import DadosLote
from radar.core.municipios import Municipio
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras, Regra
from radar.core.regras_localizacao import (
    DadosLocalizacao,
    achado_localizacao,
    achado_lugar_evitado,
)
from radar.core.texto import normalizar_texto

_CENTAVO = Decimal("0.01")


class MotivoReprovacao(StrEnum):
    ESTADO = "estado"
    CIDADE = "cidade"
    PRECO = "preço"
    DESCONTO = "desconto"
    CAIXA = "caixa"


Motivo = MotivoReprovacao | Regra


@dataclass(frozen=True)
class ResultadoEtapa1:
    imovel: Imovel
    caixa: CaixaNecessario
    sobra: Decimal
    motivos: tuple[Motivo, ...]
    achados: tuple[Achado, ...] = ()
    informativos: tuple[Informativo, ...] = ()
    so_pela_folga: bool = False
    # A nota de localização (None sem dados de localização ou sem medição do imóvel).
    localizacao: AvaliacaoLocalizacao | None = None

    @property
    def passou(self) -> bool:
        return not self.motivos


# As regras de localização precisam do ponto: não contam para decidir quem merece ser procurado.
REGRAS_DE_LOCALIZACAO = frozenset({Regra.LUGAR_EVITADO, Regra.LOCALIZACAO_FRACA})


def perto_de_passar(resultado: ResultadoEtapa1) -> bool:
    """Passa na etapa 1, ou só um motivo o reprova, sem contar as regras de localização.

    Só esses gastam consulta no geocodificador: quem está longe do que o usuário procura não é
    procurado no mapa.
    """
    return sum(1 for m in resultado.motivos if m not in REGRAS_DE_LOCALIZACAO) <= 1


def alertas(
    resultado: ResultadoEtapa1, ligadas: AbstractSet[Regra], visita: Iterable[Achado] = ()
) -> tuple[Regra, ...]:
    """Regras desligadas cujo achado foi ACHOU: avisam, mas não reprovam o imóvel.

    Olha os achados da etapa 1 e os da visita (`visita`), combinados (spec 8.3).
    """
    return tuple(
        regra
        for regra, a in combinar((*resultado.achados, *visita)).items()
        if a.resultado is ResultadoRegra.ACHOU and regra not in ligadas
    )


# O tipo é o começo da descrição do CSV ("Terreno, 360.00 de área total...").
TIPOS_TERRENO = frozenset({"terreno", "gleba"})


def _achados_csv(imovel: Imovel, preferencias: Preferencias, descricao: Descricao) -> list[Achado]:
    nao_financia = preferencias.financiar and not financiavel(imovel, preferencias)
    fonte = Fonte.CSV if imovel.lote is None else Fonte.PAGINA_LOTE
    terreno = descricao.tipo is not None and normalizar_texto(descricao.tipo) in TIPOS_TERRENO
    achados = [
        Achado(
            Regra.NAO_ACEITA_FINANCIAMENTO,
            ResultadoRegra.ACHOU if nao_financia else ResultadoRegra.PASSOU,
            fonte,
        ),
        Achado(Regra.TERRENO, ResultadoRegra.ACHOU if terreno else ResultadoRegra.PASSOU, fonte),
    ]
    if descricao.menciona_fracao:
        achados.append(Achado(Regra.FRACAO_IDEAL, ResultadoRegra.ACHOU, fonte))
    return achados


def _achados_do_lote(lote: DadosLote) -> list[Achado]:
    """O que a página do lote responde. O que ela cala nunca vira "passou"."""
    if lote.ocupado is None:
        ocupacao, nota = ResultadoRegra.NAO_VERIFICADO, "a página do lote não deixa claro"
    else:
        ocupacao = ResultadoRegra.ACHOU if lote.ocupado else ResultadoRegra.PASSOU
        nota = None
    achados = [Achado(Regra.OCUPADO, ocupacao, Fonte.PAGINA_LOTE, nota)]
    if lote.vendedor_quita_dividas:
        quita = "o vendedor diz que quita até a data do leilão"
        achados.append(
            Achado(Regra.CONDOMINIO_TRIBUTOS, ResultadoRegra.PASSOU, Fonte.PAGINA_LOTE, quita)
        )
    else:
        cala = "a página do lote não diz que o vendedor quita IPTU e condomínio"
        achados.append(
            Achado(
                Regra.CONDOMINIO_TRIBUTOS, ResultadoRegra.NAO_VERIFICADO, Fonte.PAGINA_LOTE, cala
            )
        )
    if lote.acao_por_conta_do_comprador:
        acao = "ação judicial por conta de quem arrematar"
        achados.append(Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA_LOTE, acao))
    return achados


def _informativos_do_lote(lote: DadosLote, conta_com_credito: bool) -> list[Informativo]:
    avisos = (
        (lote.valor_alvo is None, Informativo.SEM_VALOR_ALVO),
        (lote.venda_condicional, Informativo.VENDA_CONDICIONAL),
        (lote.acao_judicial, Informativo.ACAO_JUDICIAL),
        (lote.ocupado is True and conta_com_credito, Informativo.CREDITO_EM_RISCO),
    )
    return [informativo for vale, informativo in avisos if vale]


def _descricao_do_imovel(imovel: Imovel) -> Descricao:
    """O texto do CSV da Caixa; num lote, o tipo, a área e as vagas vêm dos dados dele."""
    descricao = ler_descricao(imovel.descricao)
    lote = imovel.lote
    if lote is None:
        return descricao
    return replace(descricao, tipo=lote.tipo, area_privativa=lote.area_privativa, vagas=lote.vagas)


def _achado_matricula(status: StatusDocumento | None) -> Achado | None:
    """Só o 404 prova que a matrícula não existe; erro de rede não gera achado."""
    if status is StatusDocumento.INDISPONIVEL:
        return Achado(Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.ACHOU, Fonte.DOWNLOAD)
    if status is StatusDocumento.BAIXADO:
        return Achado(Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.PASSOU, Fonte.DOWNLOAD)
    return None


def motivo_de_local(
    uf: str, cidade: str, estados: Mapping[str, frozenset[Municipio]]
) -> MotivoReprovacao | None:
    """ESTADO: UF não escolhida. CIDADE: UF escolhida com cidades e a do imóvel fora delas."""
    escolhidos = estados.get(uf)
    if escolhidos is None:
        return MotivoReprovacao.ESTADO
    if escolhidos and chave_cidade(cidade) not in {chave_cidade(m.nome) for m in escolhidos}:
        return MotivoReprovacao.CIDADE
    return None


def limite_do_caixa(preferencias: Preferencias, regras: ConfiguracaoRegras) -> Decimal:
    """O caixa disponível mais a folga do perfil."""
    return preferencias.caixa_disponivel * (1 + regras.folga_caixa_percentual / 100)


def aplicar_etapa1(
    imoveis: Iterable[Imovel],
    preferencias: Preferencias,
    custos: ParametrosCusto,
    regras: ConfiguracaoRegras,
    status_matricula: Mapping[str, StatusDocumento] | None = None,
    localizacao: DadosLocalizacao | None = None,
) -> list[ResultadoEtapa1]:
    """Etapa 1: cidade, preço, desconto, caixa e as regras que os dados já guardados respondem.

    Sem `localizacao` (o `funil --arquivo`, que não lê o banco), as regras de localização não dão
    achado nenhum.
    """
    limite = limite_do_caixa(preferencias, regras)
    resultados: list[ResultadoEtapa1] = []
    for imovel in imoveis:
        caixa = calcular_caixa_necessario(imovel, preferencias, custos)
        sobra = (preferencias.caixa_disponivel - caixa.total).quantize(_CENTAVO, ROUND_HALF_UP)
        descricao = _descricao_do_imovel(imovel)
        motivos: list[Motivo] = []
        local = motivo_de_local(imovel.uf, imovel.cidade, preferencias.estados)
        if local is not None:
            motivos.append(local)
        if not preferencias.preco_minimo <= imovel.preco <= preferencias.preco_maximo:
            motivos.append(MotivoReprovacao.PRECO)
        if imovel.desconto < preferencias.desconto_minimo:
            motivos.append(MotivoReprovacao.DESCONTO)
        if caixa.total > limite:
            motivos.append(MotivoReprovacao.CAIXA)

        achados = _achados_csv(imovel, preferencias, descricao)
        if imovel.lote is not None:
            achados.extend(_achados_do_lote(imovel.lote))
        da_matricula = _achado_matricula((status_matricula or {}).get(imovel.numero))
        if da_matricula is not None:
            achados.append(da_matricula)
        avaliacao = None
        if localizacao is not None:
            medicao = localizacao.medicoes.get(imovel.numero)
            if medicao is not None:
                avaliacao = avaliar_localizacao(medicao, localizacao.parametros)
            achados.append(achado_lugar_evitado(imovel, localizacao.lugares_evitados))
            achados.append(achado_localizacao(avaliacao, localizacao.parametros.limite))
        motivos.extend(
            a.regra
            for a in sorted(achados, key=lambda a: list(Regra).index(a.regra))
            if a.resultado is ResultadoRegra.ACHOU and a.regra in regras.ligadas
        )

        so_pela_folga = not motivos and preferencias.caixa_disponivel < caixa.total <= limite

        informativos: list[Informativo] = []
        if imovel.modalidade == Modalidade.VENDA_ONLINE:
            informativos.append(Informativo.DISPUTA)
        area = descricao.area_privativa
        if area is not None and area < regras.area_minima_m2:
            informativos.append(Informativo.AREA_PEQUENA)
        if descricao.vagas is None:
            informativos.append(Informativo.VAGA_NAO_INFORMADA)
        if imovel.lote is not None:
            com_credito = preferencias.financiar and financiavel(imovel, preferencias)
            informativos.extend(_informativos_do_lote(imovel.lote, com_credito))

        resultados.append(
            ResultadoEtapa1(
                imovel,
                caixa,
                sobra,
                tuple(motivos),
                tuple(achados),
                tuple(informativos),
                so_pela_folga,
                avaliacao,
            )
        )
    return resultados
