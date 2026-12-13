from dataclasses import replace
from decimal import Decimal
from typing import Any

from radar.core.imovel import Imovel, Modalidade
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras, Perfil, aplicar_perfil

_IMOVEL_PADRAO = Imovel(
    numero="1000000000001",
    uf="RS",
    cidade="PORTO ALEGRE",
    bairro="CENTRO",
    endereco="RUA EXEMPLO, N. 10",
    preco=Decimal("150000.00"),
    avaliacao=Decimal("187500.00"),
    desconto=Decimal("20.00"),
    aceita_financiamento=True,
    descricao=(
        "Apartamento, 50.00 de área total, 45.00 de área privativa, "
        "0.00 de área do terreno, 2 qto(s)."
    ),
    modalidade=Modalidade.VENDA_DIRETA_ONLINE,
    link="https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1000000000001",
)

_PREFERENCIAS_PADRAO = Preferencias(
    caixa_disponivel=Decimal("61000"),
    cidades=frozenset({"Porto Alegre"}),
    preco_minimo=Decimal("100000"),
    preco_maximo=Decimal("200000"),
    desconto_minimo=Decimal("10"),
    financiar=True,
    percentual_financiado=Decimal("80"),
)

_CUSTOS_PADRAO = ParametrosCusto(
    itbi_percentual_padrao=Decimal("2"),
    itbi_por_cidade={"Porto Alegre": Decimal("3")},
    registro_percentual=Decimal("1.5"),
    comissao_leiloeiro_percentual=Decimal("5"),
    manutencao_mensal=Decimal("400"),
)


def imovel(**campos: Any) -> Imovel:
    return replace(_IMOVEL_PADRAO, **campos)


def preferencias(**campos: Any) -> Preferencias:
    return replace(_PREFERENCIAS_PADRAO, **campos)


def custos(**campos: Any) -> ParametrosCusto:
    return replace(_CUSTOS_PADRAO, **campos)


def regras(**campos: Any) -> ConfiguracaoRegras:
    return replace(aplicar_perfil(Perfil.CONSERVADOR), **campos)


TITULO = " Lista de Imóveis da Caixa;;Data de geração:;11/12/2026;;;;;;;"
CABECALHO = (
    " N° do imóvel;UF;Cidade;Bairro;Endereço;Preço;Valor de avaliação;Desconto;"
    "Financiamento;Descrição;Modalidade de venda;Link de acesso"
)
LINHA_OK = (
    " 1000000000001 ;RS ;PORTO ALEGRE ;SÃO JOÃO ; RUA EXEMPLO, N. 10 ;150.000,00;"
    "187.500,00;20.00;Sim;Apartamento, 50.00 de área total, 1 vaga(s) de garagem.;"
    "Venda Direta Online;"
    "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1000000000001"
)


def montar_csv(*linhas: str) -> bytes:
    return "\n".join([TITULO, CABECALHO, "", *linhas, ""]).encode("iso-8859-1")


TOML_VALIDO = """\
[preferencias]
caixa_disponivel = 61000
cidades = ["Porto Alegre"]
preco_minimo = 100000
preco_maximo = 200000
desconto_minimo = 10
financiar = true
percentual_financiado = 80

[custos]
itbi_percentual_padrao = 2
registro_percentual = 1.5
comissao_leiloeiro_percentual = 5
manutencao_mensal = 400

[custos.itbi_por_cidade]
"Porto Alegre" = 3
"""
