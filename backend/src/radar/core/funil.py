from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra, combinar
from radar.core.caixa import CaixaNecessario, calcular_caixa_necessario
from radar.core.descricao import Descricao, ler_descricao
from radar.core.documentos import StatusDocumento
from radar.core.geocodificacao import chave_cidade
from radar.core.imovel import Imovel, Modalidade
from radar.core.localizacao import AvaliacaoLocalizacao, avaliar_localizacao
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
    nao_financia = preferencias.financiar and not imovel.aceita_financiamento
    terreno = descricao.tipo is not None and normalizar_texto(descricao.tipo) in TIPOS_TERRENO
    achados = [
        Achado(
            Regra.NAO_ACEITA_FINANCIAMENTO,
            ResultadoRegra.ACHOU if nao_financia else ResultadoRegra.PASSOU,
            Fonte.CSV,
        ),
        Achado(
            Regra.TERRENO, ResultadoRegra.ACHOU if terreno else ResultadoRegra.PASSOU, Fonte.CSV
        ),
    ]
    if descricao.menciona_fracao:
        achados.append(Achado(Regra.FRACAO_IDEAL, ResultadoRegra.ACHOU, Fonte.CSV))
    return achados


def _achado_matricula(status: StatusDocumento | None) -> Achado | None:
    """Só o 404 prova que a matrícula não existe; erro de rede não gera achado."""
    if status is StatusDocumento.INDISPONIVEL:
        return Achado(Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.ACHOU, Fonte.DOWNLOAD)
    if status is StatusDocumento.BAIXADO:
        return Achado(Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.PASSOU, Fonte.DOWNLOAD)
    return None


def _motivo_de_local(
    imovel: Imovel, estados: Mapping[str, frozenset[Municipio]]
) -> MotivoReprovacao | None:
    """ESTADO: UF não escolhida. CIDADE: UF escolhida com cidades e a do imóvel fora delas."""
    escolhidos = estados.get(imovel.uf)
    if escolhidos is None:
        return MotivoReprovacao.ESTADO
    if escolhidos and chave_cidade(imovel.cidade) not in {chave_cidade(m.nome) for m in escolhidos}:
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
        descricao = ler_descricao(imovel.descricao)
        motivos: list[Motivo] = []
        motivo_de_local = _motivo_de_local(imovel, preferencias.estados)
        if motivo_de_local is not None:
            motivos.append(motivo_de_local)
        if not preferencias.preco_minimo <= imovel.preco <= preferencias.preco_maximo:
            motivos.append(MotivoReprovacao.PRECO)
        if imovel.desconto < preferencias.desconto_minimo:
            motivos.append(MotivoReprovacao.DESCONTO)
        if caixa.total > limite:
            motivos.append(MotivoReprovacao.CAIXA)

        achados = _achados_csv(imovel, preferencias, descricao)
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
