"""Editais escritos à mão para os testes do parser e da extração de texto.

Imitam a forma do texto que o `pypdf` extrai de um edital real de Leilão SFI: um resumo no
começo, uma seção numerada com as datas, o site e o leiloeiro, uma frase final que repete as
datas e a tabela de imóveis do anexo. As frases e tudo o mais aqui são inventados: leiloeiro,
site, datas e valores. Texto real nunca entra no repositório.
"""

EDITAL_COMPLETO = """EDITAL DE LEILÃO PÚBLICO Nº 0000/0000 EXEMPLO
RESUMO
1º LEILÃO - DATA e HORÁRIO: 15 de janeiro de 2027, às 10:00h.
2º LEILÃO - DATA e HORÁRIO: 29 de janeiro de 2027, às 10:00h.
LOCAL DA SESSÃO DO LEILÃO:  No site https://leiloeiro-exemplo.com.br
LEILOEIRO(A) OFICIAL:  LEILOEIRO EXEMPLO
CPF: 000.000.000-00
E-mail: contato@leiloeiro-exemplo.com.br
RESULTADO: publicado em https://www.exemplo.gov.br/resultados , depois da sessão.

1 – QUANDO E ONDE
1.1 – Data e Hora da Sessão do 1º Leilão: 15/01/2027 às 10:00h.
1.2 – Data e Hora da Sessão do 2º Leilão: 29/01/2027 às 10:00h.
1.3 – Local da Sessão do Leilão: ver o endereço eletrônico abaixo
1.4 – Leiloeiro Oficial: LEILOEIRO EXEMPLO
1.5 – Site do Leiloeiro: https://leiloeiro-exemplo.com.br
1.6 – Homologação (vale para 1º e 2° Leilão): a partir de 03/02/2027.

5.2 – Inscrições: use o endereço citado no item 1.5.

Lembrete: 1º Leilão marcado para 15/01/2027, 10:00h; se sobrar lote, vai ao 2º Leilão
marcado para 29/01/2027, 10:00h. Endereço: site do leiloeiro https://leiloeiro-exemplo.com.br.

ANEXO – LISTA DE IMÓVEIS
VALOR DE
VENDA
1º LEILÃO
(R$)
VALOR DE
VENDA
2º LEILÃO
(R$)
RUA EXEMPLO, 100 120.000,00 80.000,00
"""

EDITAL_SO_2O_LEILAO = """EDITAL DE LEILÃO PÚBLICO Nº 0000/0000 EXEMPLO
RESUMO
1º LEILÃO - DATA e HORÁRIO: a definir.
2º LEILÃO - DATA e HORÁRIO: 29 de janeiro de 2027, às 10:00h.
LEILOEIRO(A) OFICIAL:  LEILOEIRO EXEMPLO
"""

PDF_TEXTO = "1º LEILÃO: 15/01/2027"


def montar_pdf(texto: str) -> bytes:
    """PDF mínimo de uma página, com Helvetica e WinAnsi, e a tabela xref com offsets certos."""
    conteudo = b"BT /F1 12 Tf 72 720 Td (" + texto.encode("cp1252") + b") Tj ET" if texto else b""
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(conteudo)).encode() + b" >>\nstream\n" + conteudo + b"\nendstream",
    ]
    pdf = b"%PDF-1.4\n"
    offsets = []
    for numero, objeto in enumerate(objetos, start=1):
        offsets.append(len(pdf))
        pdf += str(numero).encode() + b" 0 obj\n" + objeto + b"\nendobj\n"
    inicio_xref = len(pdf)
    pdf += b"xref\n0 " + str(len(objetos) + 1).encode() + b"\n0000000000 65535 f \n"
    for offset in offsets:
        pdf += f"{offset:010d} 00000 n \n".encode()
    pdf += b"trailer\n<< /Size " + str(len(objetos) + 1).encode() + b" /Root 1 0 R >>\n"
    pdf += b"startxref\n" + str(inicio_xref).encode() + b"\n%%EOF\n"
    return pdf


PDF_COM_TEXTO = montar_pdf(PDF_TEXTO)
PDF_SEM_TEXTO = montar_pdf("")
