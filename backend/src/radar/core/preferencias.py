from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from radar.core.geocodificacao import chave_cidade
from radar.core.municipios import Municipio


@dataclass(frozen=True)
class Preferencias:
    caixa_disponivel: Decimal
    estados: Mapping[str, frozenset[Municipio]]  # UF -> cidades; conjunto vazio = todas
    preco_minimo: Decimal
    preco_maximo: Decimal
    desconto_minimo: Decimal
    financiar: bool
    percentual_financiado: Decimal


@dataclass(frozen=True)
class ParametrosCusto:
    itbi_percentual_padrao: Decimal
    itbi_por_municipio: Mapping[Municipio, Decimal]
    registro_percentual: Decimal
    comissao_leiloeiro_percentual: Decimal
    manutencao_mensal: Decimal

    def itbi_percentual(self, uf: str, cidade: str) -> Decimal:
        alvo = chave_cidade(cidade)
        for municipio, percentual in self.itbi_por_municipio.items():
            if municipio.uf == uf and chave_cidade(municipio.nome) == alvo:
                return percentual
        return self.itbi_percentual_padrao
