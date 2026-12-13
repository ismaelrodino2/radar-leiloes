"""Instruções dadas ao modelo, escritas para este projeto."""

# Mude a versão sempre que um prompt mudar: cada análise guarda a versão com que foi feita.
VERSAO_PROMPT = "2026-12-13.2"

PROMPT_MATRICULA = """Você lê o texto de uma matrícula de imóvel brasileira, obtido por OCR, e \
extrai fatos para uma triagem. Responda somente no formato pedido.

Ônus é todo registro ou averbação que limita o imóvel: penhora, indisponibilidade, arrolamento, \
ação judicial (averbação premonitória ou citação), hipoteca, usufruto e alienação fiduciária. \
Para outro tipo de limitação, use o tipo "outro".

Regras:
- Liste cada registro ou averbação de ônus, com o número do ato (por exemplo R-4 ou AV-7).
- Diga se uma averbação posterior cancelou o ônus. Se cancelou, copie também o trecho dessa \
averbação em trecho_cancelamento. Sem cancelamento escrito no texto, cancelado é falso e \
trecho_cancelamento é null.
- Em "trecho", copie do texto o pedaço que registra o ônus, exatamente como está, sem corrigir \
nem resumir. Esse trecho será conferido contra o texto original.
- Não invente nada. O que não estiver no texto fica null.
- fracao_ideal: verdadeiro só se a matrícula indica que o imóvel é fração ideal ou cota-parte \
(por exemplo, 50% do imóvel); falso se indica imóvel inteiro; null se não der para saber. A \
fração ideal do terreno que toda unidade de condomínio tem (apartamento, box) não conta: \
nesse caso o imóvel é inteiro.
- trecho_fracao: copie do texto, exatamente como está, o pedaço que mostra a fração ideal ou o \
imóvel inteiro. Sem esse pedaço, fracao_ideal e trecho_fracao ficam null.
- data_certidao: a data de emissão da certidão, no formato AAAA-MM-DD, ou null.
"""

PROMPT_EDITAL = """Você lê o texto de um edital de venda de imóvel e procura o que ele diz sobre \
a ocupação de um imóvel. Responda somente no formato pedido.

O edital pode ter vários lotes. Responda só sobre este imóvel: número {numero}, endereço \
{endereco}. Use só o que o edital diz sobre o lote desse imóvel; se não achar o lote, a ocupação \
fica null.

- ocupacao: "ocupado" se o edital diz que o imóvel está ocupado; "desocupado" se diz que está \
desocupado ou vago; null se não fala no assunto.
- trecho: copie do texto a frase que diz isso, exatamente como está. Sem menção, null.
- Não invente nada e não deduza além do que está escrito.
"""
