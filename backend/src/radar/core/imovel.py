from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from radar.core.lote import DadosLote


class FonteImovel(StrEnum):
    """O site de onde o imóvel veio. Cada fonte tem a própria lista por estado."""

    CAIXA = "caixa"
    MEGA = "mega"

    @property
    def site(self) -> str:
        """O nome do site, para mostrar."""
        return "Caixa" if self is FonteImovel.CAIXA else "Mega Leilões"

    @property
    def rotulo_do_link(self) -> str:
        return "Abrir na Caixa" if self is FonteImovel.CAIXA else f"Abrir no {self.site}"


class Modalidade(StrEnum):
    VENDA_DIRETA_ONLINE = "Venda Direta Online"
    VENDA_ONLINE = "Venda Online"
    LICITACAO_ABERTA = "Licitação Aberta"
    LEILAO_SFI = "Leilão SFI"
    # Leiloeiro do banco (Santander no Mega): o banco aprova ou recusa o maior lance.
    LEILAO_CONDICIONADO = "Leilão condicionado"
    DESCONHECIDA = "Desconhecida"

    @property
    def cobra_comissao(self) -> bool:
        return self in {
            Modalidade.LICITACAO_ABERTA,
            Modalidade.LEILAO_SFI,
            Modalidade.LEILAO_CONDICIONADO,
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
    # O que só um lote de leiloeiro traz; None nos imóveis da Caixa.
    lote: DadosLote | None = None

    @property
    def rotulo_preco(self) -> str:
        """Que preço é esse: em leilão, o preço final pode ser maior que o mostrado."""
        if self.lote is not None:
            return "valor alvo" if self.lote.valor_alvo is not None else "lance inicial"
        return "lance mínimo" if self.modalidade is Modalidade.LEILAO_SFI else "preço"
