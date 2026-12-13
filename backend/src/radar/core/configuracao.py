from dataclasses import dataclass, field

from radar.core.localizacao import ParametrosLocalizacao
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras


@dataclass(frozen=True)
class Configuracao:
    preferencias: Preferencias
    custos: ParametrosCusto
    regras: ConfiguracaoRegras
    # O limite e os pontos da nota de localização (parâmetros seus; trocar não pede nova medição).
    localizacao: ParametrosLocalizacao = field(default_factory=ParametrosLocalizacao)
