"""Textos sintéticos de matrícula e edital, escritos à mão, com dados fictícios."""

MATRICULA_COM_PENHORA = """MATRÍCULA Nº 00.000
IMÓVEL: apartamento 101, bloco A, na RUA EXEMPLO, nº 0, com área privativa
de 50,00 m2, nesta cidade fictícia.

R-1 COMPRA E VENDA. Adquirente: FULANO DE TAL, brasileiro, CPF 000.000.000-00,
casado com BELTRANA DA SILVA. Data: 01/01/2000.

R-2 ALIENAÇÃO FIDUCIÁRIA. O adquirente deu o imóvel em alienação fiduciária
à CAIXA EXEMPLO, credora fiduciária. Data: 02/02/2001.

AV-3 CONSOLIDAÇÃO da propriedade em nome da credora fiduciária.
Data: 03/03/2010.

R-4 PENHORA. Penhora do imóvel em ação de execução, processo nº 0000000,
em favor de EMPRESA EXEMPLO LTDA, CNPJ 00.000.000/0001-00. Data: 04/04/2012.
"""

MATRICULA_PENHORA_CANCELADA = (
    MATRICULA_COM_PENHORA
    + """
AV-5 CANCELAMENTO. Fica cancelada a penhora objeto do R-4, por ordem do
juízo da execução. Data: 05/05/2014.
"""
)

# A mesma matrícula, com a data de emissão da certidão no fim (28/08/2026).
MATRICULA_COM_CERTIDAO = (
    MATRICULA_COM_PENHORA
    + """
CERTIDÃO emitida em 28/08/2026 por um cartório fictício, para fins de exemplo.
"""
)

# Uma penhora cujo trecho tem um CNPJ: o modelo externo recebe o texto anonimizado e cita o
# trecho com o rótulo no lugar do número.
MATRICULA_PENHORA_COM_CNPJ = (
    MATRICULA_COM_PENHORA
    + """
R-7 PENHORA em execução fiscal contra o titular do CNPJ 11.111.111/0001-11,
processo nº 0000001. Data: 07/07/2017.
"""
)
TRECHO_PENHORA_ANONIMIZADO = "R-7 PENHORA em execução fiscal contra o titular do CNPJ [CNPJ]"

# Trecho de MATRICULA_COM_PENHORA, como o modelo o citaria.
TRECHO_PENHORA = "R-4 PENHORA. Penhora do imóvel em ação de execução"

EDITAL_OCUPADO = (
    "O imóvel objeto deste edital encontra-se ocupado por terceiros, "
    "e a desocupação ficará por conta do comprador."
)

MATRICULA_FRACAO_IDEAL = (
    MATRICULA_COM_PENHORA
    + """
AV-6 Fica constando que o adquirente detém a fração ideal de 50% do imóvel.
Data: 06/06/2015.
"""
)
TRECHO_FRACAO = "detém a fração ideal de 50% do imóvel"
TRECHO_IMOVEL_INTEIRO = "IMÓVEL: apartamento 101, bloco A, na RUA EXEMPLO"

_CLAUSULAS = (
    " As condições de pagamento, as despesas e os prazos seguem as cláusulas deste edital, "
    "que o interessado deve ler por inteiro antes de dar qualquer lance."
)

# Um edital mais longo (o radar só lê texto com pelo menos 500 caracteres), com o número do imóvel
# (fictício, com pontuação e zero à esquerda) perto da frase da ocupação.
EDITAL_OCUPADO_LONGO = (
    "EDITAL DE LEILÃO PÚBLICO Nº 0000/0000. LEILOEIRO EXEMPLO torna público o leilão "
    "do imóvel nº 0.1000.0000000-01, situado na RUA EXEMPLO, nº 0, numa cidade fictícia. "
    + EDITAL_OCUPADO
    + _CLAUSULAS * 4
)

# Edital de dois lotes: o lote 1 (imóvel ...001) está desocupado; o lote 2 (imóvel ...002), longe
# no texto, está ocupado.
EDITAL_DOIS_LOTES = (
    "EDITAL DE LEILÃO PÚBLICO Nº 0000/0000. LOTE 1: imóvel nº 1000000000001, na RUA EXEMPLO, "
    "nº 10. O imóvel do lote 1 encontra-se desocupado e livre de pessoas."
    + _CLAUSULAS * 25
    + " LOTE 2: imóvel nº 1000000000002, na RUA EXEMPLO, nº 20. "
    + EDITAL_OCUPADO
)
