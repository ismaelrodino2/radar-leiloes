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

# Trecho de MATRICULA_COM_PENHORA, como o modelo o citaria.
TRECHO_PENHORA = "R-4 PENHORA. Penhora do imóvel em ação de execução"

EDITAL_OCUPADO = (
    "O imóvel objeto deste edital encontra-se ocupado por terceiros, "
    "e a desocupação ficará por conta do comprador."
)

# Um edital mais longo (o radar só lê texto com pelo menos 500 caracteres).
EDITAL_OCUPADO_LONGO = (
    "EDITAL DE LEILÃO PÚBLICO Nº 0000/0000. LEILOEIRO EXEMPLO torna público o leilão "
    "do imóvel descrito abaixo, situado na RUA EXEMPLO, nº 0, numa cidade fictícia. "
    + EDITAL_OCUPADO
    + (
        " As condições de pagamento, as despesas e os prazos seguem as cláusulas deste edital, "
        "que o interessado deve ler por inteiro antes de dar qualquer lance."
    )
    * 4
)
