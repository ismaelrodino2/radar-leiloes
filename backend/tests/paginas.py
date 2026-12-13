"""Páginas de detalhe da Caixa escritas à mão para os testes do parser.

Imitam a estrutura e o vocabulário das páginas reais capturadas pela extensão, mas tudo aqui é
fictício: ids, endereço (`RUA EXEMPLO`), valores e nomes. Texto real nunca entra no repositório.
Os marcadores de lista das páginas reais são espaços não separáveis (\\u00a0), como aqui.
"""

from radar.core.pagina import Link

_B = "\u00a0"  # marcador de lista, como na página real


def pagina_com_despesas(despesas: str, titulo: str = "RESIDENCIAL EXEMPLO") -> str:
    """Página inteira; `despesas` entra na seção de despesas, logo depois do título dela."""
    return f"""Início › Imóveis à venda › Detalhe

{titulo}

Valor de avaliação: R$ 160.000,00
Valor mínimo de venda: R$ 96.000,00 ( desconto de 40%)

Tipo de imóvel: Apartamento
Quartos: 3
Número do imóvel: 100000000001-0
Matrícula(s): 12345
Comarca: CIDADE EXEMPLO-RS
Ofício: 99
Inscrição imobiliária: 0000000

Área total = 60,00m2
Área privativa = 45,00m2

Endereço:
RUA EXEMPLO,N. 10 APTO. 101, BAIRRO EXEMPLO - CEP: 99999-999, CIDADE EXEMPLO

Baixar matrícula do imóvel

Descrição:
Três dormitórios, banheiro social, sala e copa.

COMO PAGAR:
{_B}Recursos próprios.
{_B}Aceita crédito imobiliário SBPE, após análise.

COMO FICAM AS DESPESAS:
{despesas}

{_B}Corretores credenciados
Galeria de fotos
"""


# Escritas com palavras próprias; só o vocabulário que o parser procura imita a página real.
CONDOMINIO_10 = (
    f"{_B}Condomínio: dívidas a cargo do comprador, limitadas a 10% da avaliação. "
    "O excedente fica a cargo da CAIXA."
)
TRIBUTOS_10 = (
    f"{_B}Tributos: débitos por conta do comprador somente se forem inferiores a 10% da "
    "avaliação. A CAIXA quita o que exceder esse limite."
)

# Condomínio e tributos em linhas separadas, com o limite de 10%; nada sobre gravame.
PAGINA_SEM_ONUS = pagina_com_despesas(f"{CONDOMINIO_10}\n{TRIBUTOS_10}")

# Variante de campanha: um prefixo com " - " e condomínio e tributos na mesma linha.
PAGINA_LIMITE_10 = pagina_com_despesas(
    f"{_B}Imóvel participante da Campanha Exemplo Sul - "
    f"{CONDOMINIO_10.removeprefix(_B)} {TRIBUTOS_10.removeprefix(_B)}"
)

# O ônus numa frase e, na frase seguinte, a regularização que cabe ao arrematante.
PAGINA_GRAVAME_COMPRADOR = pagina_com_despesas(
    f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n\n"
    f"{_B}Imóvel com penhora e indisponibilidade registradas na matrícula.\n"
    f"{_B}Regularização a cargo do arrematante."
)

# Tudo por conta do comprador, sem limite.
PAGINA_CONDOMINIO_SEM_LIMITE = pagina_com_despesas(
    f"{_B}Condomínio: todas as dívidas por conta do comprador.\n"
    f"{_B}Tributos: todos os débitos por conta do comprador."
)

# Cita gravame numa frase que não diz quem regulariza: o parser não deve chutar.
PAGINA_TRECHO_ESTRANHO = pagina_com_despesas(
    f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n\n{_B}Há gravame registrado, ainda em estudo pela CAIXA."
)

# Páginas que carregam no site da Caixa, mas não são a de detalhe de um imóvel.
PAGINA_INDISPONIVEL = """Início › Imóveis à venda

O imóvel que você procura não está mais disponível.
Volte à busca para ver outras ofertas.
"""

# Página de Leilão SFI: matrícula e edital em PDF, site do leiloeiro e galeria.
LINKS_SFI = (
    Link("Imóveis à venda", "https://venda-imoveis.caixa.gov.br/sistema/index.asp"),
    Link(
        "Baixar matrícula do imóvel",
        "https://venda-imoveis.caixa.gov.br/editais/matricula/RS/0000000000001.pdf",
    ),
    Link(
        "Baixar edital e anexos", "https://venda-imoveis.caixa.gov.br/editais/EL00000000CPAEX.PDF"
    ),
    Link("Dê seu lance", "https://leiloeiro-exemplo.com.br/lote/1"),
    Link("Corretores credenciados", "javascript:corretores();"),
    Link(
        "Galeria de fotos",
        "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1000000000001#",
    ),
)

# Página de Venda Online: o botão da matrícula abre por JavaScript (href termina em "#").
LINKS_VENDA_ONLINE = (
    Link("Imóveis à venda", "https://venda-imoveis.caixa.gov.br/sistema/index.asp"),
    Link(
        "Baixar matrícula do imóvel",
        "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1000000000001#",
    ),
    Link("Regras da Venda Online", "javascript:regrasVendaOnline();"),
    Link("Formas de pagamento", "javascript:formasPagamento();"),
    Link("Corretores credenciados", "javascript:corretores();"),
)
