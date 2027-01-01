from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class FonteImovel(StrEnum):
    """O site de onde o imóvel veio. Cada fonte tem a própria lista por estado."""

    CAIXA = "caixa"
    MEGA = "mega"


class Modalidade(StrEnum):
    VENDA_DIRETA_ONLINE = "Venda Direta Online"
    VENDA_ONLINE = "Venda Online"
    LICITACAO_ABERTA = "Licitação Aberta"
    LEILAO_SFI = "Leilão SFI"
    DESCONHECIDA = "Desconhecida"

    @property
    def cobra_comissao(self) -> bool:
        return self in {
            Modalidade.LICITACAO_ABERTA,
            Modalidade.LEILAO_SFI,
            Modalidade.DESCONHECIDA,
        }


@dataclass(frozen=True)
class Imovel:
    numero: str
    uf: str
    cidade: str
    bairro: str
    endereco: str
    preco: Decimal
    avaliacao: Decimal
    desconto: Decimal
    aceita_financiamento: bool
    descricao: str
    modalidade: Modalidade
    link: str
    fonte: FonteImovel = FonteImovel.CAIXA
