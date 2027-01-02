"""O que só um lote de leiloeiro traz (hoje, os do Santander no Mega Leilões). Puro, sem I/O.

Nada aqui é deduzido: o que a página não diz fica `None` (ou falso, quando falso é o lado
prudente: `vendedor_quita_dividas` só é verdadeiro com a frase da página).
"""

from dataclasses import dataclass, fields
from datetime import datetime
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class DadosLote:
    tipo: str  # "Casa", "Apartamento", "Terreno"...: a categoria do lote no site
    lance_inicial: Decimal
    # O valor que o vendedor espera. Quando existe, é o `preco` do imóvel.
    valor_alvo: Decimal | None
    leilao_em: datetime | None
    ocupado: bool | None
    # A página diz que o vendedor quita IPTU e condomínio (ou só o IPTU, em casa sem condomínio).
    vendedor_quita_dividas: bool = False
    # O mínimo a financiar que a página exige; None quando o lote não aceita financiamento.
    financiamento_minimo: Decimal | None = None
    venda_condicional: bool = False  # o banco pode recusar o maior lance
    acao_judicial: bool = False
    acao_por_conta_do_comprador: bool = False
    area_privativa: Decimal | None = None
    vagas: int | None = None
    link_matricula: str | None = None

    def para_json(self) -> dict[str, Any]:
        """Forma guardada no banco: dinheiro em texto e data em ISO, com o fuso."""
        return {c.name: _para_json(getattr(self, c.name)) for c in fields(self)}

    @classmethod
    def de_json(cls, guardado: dict[str, Any]) -> "DadosLote":
        dados = dict(guardado)
        for nome in ("lance_inicial", "valor_alvo", "financiamento_minimo", "area_privativa"):
            if dados.get(nome) is not None:
                dados[nome] = Decimal(dados[nome])
        if dados.get("leilao_em") is not None:
            dados["leilao_em"] = datetime.fromisoformat(dados["leilao_em"])
        return cls(**dados)


def _para_json(valor: Any) -> Any:
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, datetime):
        return valor.isoformat()
    return valor


def lote_encerrado(lote: DadosLote | None, agora: datetime) -> bool:
    """O leilão do lote já aconteceu; sem data na página, nunca."""
    return lote is not None and lote.leilao_em is not None and lote.leilao_em < agora
