from dataclasses import dataclass

from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras


@dataclass(frozen=True)
class Configuracao:
    preferencias: Preferencias
    custos: ParametrosCusto
    regras: ConfiguracaoRegras
