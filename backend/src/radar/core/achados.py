from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from radar.core.regras import Regra


class ResultadoRegra(StrEnum):
    PASSOU = "passou"
    NAO_VERIFICADO = "nao_verificado"
    ACHOU = "achou"


_GRAVIDADE = {
    ResultadoRegra.PASSOU: 0,
    ResultadoRegra.NAO_VERIFICADO: 1,
    ResultadoRegra.ACHOU: 2,
}


class Fonte(StrEnum):
    CSV = "descrição do CSV"
    PAGINA = "página da Caixa"
    DOWNLOAD = "download da matrícula"
    MATRICULA_IA = "matrícula, lida por IA"
    EDITAL_IA = "edital, lido por IA"
    ANOTACAO = "anotação sua"
    MAPAS = "mapas públicos"


@dataclass(frozen=True)
class Achado:
    regra: Regra
    resultado: ResultadoRegra
    fonte: Fonte
    nota: str | None = None


class Informativo(StrEnum):
    DISPUTA = "modalidade com disputa"
    AREA_PEQUENA = "área pequena"
    VAGA_NAO_INFORMADA = "vaga não informada: confirme se existe e se tem matrícula própria"
    LEILAO_ENCERRADO = "leilão encerrado, aguardando atualização da Caixa"
    ALIENACAO_FIDUCIARIA = "alienação fiduciária na matrícula (comum em imóvel retomado pelo banco)"


def combinar(achados: Iterable[Achado]) -> dict[Regra, Achado]:
    """Por regra, fica o achado mais grave; no empate, o primeiro."""
    resultado: dict[Regra, Achado] = {}
    for achado in achados:
        atual = resultado.get(achado.regra)
        if atual is None or _GRAVIDADE[achado.resultado] > _GRAVIDADE[atual.resultado]:
            resultado[achado.regra] = achado
    return resultado
