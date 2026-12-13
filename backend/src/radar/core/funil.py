from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra, combinar
from radar.core.caixa import CaixaNecessario, calcular_caixa_necessario
from radar.core.descricao import ler_descricao
from radar.core.documentos import StatusDocumento
from radar.core.imovel import Imovel, Modalidade
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras, Regra
from radar.core.texto import normalizar_texto

_CENTAVO = Decimal("0.01")


class MotivoReprovacao(StrEnum):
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

    @property
    def passou(self) -> bool:
        return not self.motivos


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


def _achados_csv(
    imovel: Imovel, preferencias: Preferencias, mencionou_fracao: bool
) -> list[Achado]:
    nao_financia = preferencias.financiar and not imovel.aceita_financiamento
    achados = [
        Achado(
            Regra.NAO_ACEITA_FINANCIAMENTO,
            ResultadoRegra.ACHOU if nao_financia else ResultadoRegra.PASSOU,
            Fonte.CSV,
        )
    ]
    if mencionou_fracao:
        achados.append(Achado(Regra.FRACAO_IDEAL, ResultadoRegra.ACHOU, Fonte.CSV))
    return achados


def _achado_matricula(status: StatusDocumento | None) -> Achado | None:
    """Só o 404 prova que a matrícula não existe; erro de rede não gera achado."""
    if status is StatusDocumento.INDISPONIVEL:
        return Achado(Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.ACHOU, Fonte.DOWNLOAD)
    if status is StatusDocumento.BAIXADO:
        return Achado(Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.PASSOU, Fonte.DOWNLOAD)
    return None


def aplicar_etapa1(
    imoveis: Iterable[Imovel],
    preferencias: Preferencias,
    custos: ParametrosCusto,
    regras: ConfiguracaoRegras,
    status_matricula: Mapping[str, StatusDocumento] | None = None,
) -> list[ResultadoEtapa1]:
    cidades = {normalizar_texto(c) for c in preferencias.cidades}
    limite = preferencias.caixa_disponivel * (1 + regras.folga_caixa_percentual / 100)
    resultados: list[ResultadoEtapa1] = []
    for imovel in imoveis:
        caixa = calcular_caixa_necessario(imovel, preferencias, custos)
        sobra = (preferencias.caixa_disponivel - caixa.total).quantize(_CENTAVO, ROUND_HALF_UP)
        descricao = ler_descricao(imovel.descricao)
        motivos: list[Motivo] = []
        if cidades and normalizar_texto(imovel.cidade) not in cidades:
            motivos.append(MotivoReprovacao.CIDADE)
        if not preferencias.preco_minimo <= imovel.preco <= preferencias.preco_maximo:
            motivos.append(MotivoReprovacao.PRECO)
        if imovel.desconto < preferencias.desconto_minimo:
            motivos.append(MotivoReprovacao.DESCONTO)
        if caixa.total > limite:
            motivos.append(MotivoReprovacao.CAIXA)

        achados = _achados_csv(imovel, preferencias, descricao.menciona_fracao)
        da_matricula = _achado_matricula((status_matricula or {}).get(imovel.numero))
        if da_matricula is not None:
            achados.append(da_matricula)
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
            )
        )
    return resultados
