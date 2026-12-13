from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType


class Regra(StrEnum):
    NAO_ACEITA_FINANCIAMENTO = "nao_aceita_financiamento"
    GRAVAME = "gravame"
    CONDOMINIO_TRIBUTOS = "condominio_tributos"
    FRACAO_IDEAL = "fracao_ideal"
    MATRICULA_INDISPONIVEL = "matricula_indisponivel"
    OCUPADO = "ocupado"


class Perfil(StrEnum):
    CONSERVADOR = "conservador"
    EQUILIBRADO = "equilibrado"
    AGRESSIVO = "agressivo"


REGRAS_POR_PERFIL: Mapping[Perfil, frozenset[Regra]] = MappingProxyType(
    {
        Perfil.CONSERVADOR: frozenset(Regra),
        Perfil.EQUILIBRADO: frozenset(
            {
                Regra.GRAVAME,
                Regra.FRACAO_IDEAL,
                Regra.MATRICULA_INDISPONIVEL,
                Regra.OCUPADO,
            }
        ),
        Perfil.AGRESSIVO: frozenset(),
    }
)

FOLGA_POR_PERFIL: Mapping[Perfil, Decimal] = MappingProxyType(
    {
        Perfil.CONSERVADOR: Decimal(0),
        Perfil.EQUILIBRADO: Decimal(0),
        Perfil.AGRESSIVO: Decimal(10),
    }
)


@dataclass(frozen=True)
class ConfiguracaoRegras:
    perfil: Perfil
    ligadas: frozenset[Regra]
    folga_caixa_percentual: Decimal
    area_minima_m2: Decimal

    @property
    def alterado(self) -> bool:
        return (
            self.ligadas != REGRAS_POR_PERFIL[self.perfil]
            or self.folga_caixa_percentual != FOLGA_POR_PERFIL[self.perfil]
        )


def aplicar_perfil(perfil: Perfil, area_minima_m2: Decimal = Decimal(30)) -> ConfiguracaoRegras:
    return ConfiguracaoRegras(
        perfil=perfil,
        ligadas=REGRAS_POR_PERFIL[perfil],
        folga_caixa_percentual=FOLGA_POR_PERFIL[perfil],
        area_minima_m2=area_minima_m2,
    )
