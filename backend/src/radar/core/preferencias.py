from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from radar.core.texto import normalizar_texto


@dataclass(frozen=True)
class Preferencias:
    caixa_disponivel: Decimal
    cidades: frozenset[str]  # vazio = todas
    preco_minimo: Decimal
    preco_maximo: Decimal
    desconto_minimo: Decimal
    financiar: bool
    percentual_financiado: Decimal


@dataclass(frozen=True)
class ParametrosCusto:
    itbi_percentual_padrao: Decimal
    itbi_por_cidade: Mapping[str, Decimal]
    registro_percentual: Decimal
    comissao_leiloeiro_percentual: Decimal
    manutencao_mensal: Decimal

    def itbi_percentual(self, cidade: str) -> Decimal:
        alvo = normalizar_texto(cidade)
        for nome, percentual in self.itbi_por_cidade.items():
            if normalizar_texto(nome) == alvo:
                return percentual
        return self.itbi_percentual_padrao
