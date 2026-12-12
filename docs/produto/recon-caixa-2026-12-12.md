# Reconhecimento da fonte Caixa (RS), 12/12/2026

Verificação feita antes do design da v1.0. Os arquivos baixados ficam em `dados/caixa/`, que o git ignora.

## CSV do RS

- Endereço: `https://venda-imoveis.caixa.gov.br/listaweb/Lista_imoveis_RS.csv`. Baixa por HTTP simples, sem bloqueio (cerca de 450 KB).
- Encoding latino (ISO-8859-1), separador `;`. A 1ª linha é um título com a data de geração, a 2ª é o cabeçalho e os dados começam na 4ª.
- Colunas: N° do imóvel, UF, Cidade, Bairro, Endereço, Preço, Valor de avaliação, Desconto, Financiamento, Descrição, Modalidade de venda, Link de acesso.
- Valores em formato brasileiro (`316.368,95`). O desconto usa ponto decimal (`47.72`). Os campos de texto vêm com espaços sobrando.
- `Financiamento` é Sim/Não: o filtro de financiamento sai direto do CSV.
- `Descrição` traz tipo, área total, área privativa, área do terreno, quartos e, quando existe, "N vaga(s) de garagem".
- Em 11/12/2026: 1.291 imóveis. Modalidades: Leilão SFI 851, Venda Online 157, Venda Direta Online 151, Licitação Aberta 132.
- Só 89 aceitam financiamento. Entre R$ 100 e 200 mil com financiamento: 25 no RS, 11 em Porto Alegre.
- No Leilão SFI o preço do CSV é o mínimo do 2º leilão e pode passar da avaliação (desconto 0). As datas dos leilões não estão no CSV.

## Página de detalhe

- Por script (requisição HTTP simples), ela redireciona para um sistema anti-robô (Radware Bot Manager). No navegador, ela abre normalmente.
- O radar não vai contornar esse bloqueio (política do projeto). A coleta automática da v1.0 fica só com o CSV.
- O que só existe na página de detalhe: formas de pagamento (SBPE, FGTS), regras de condomínio e tributos (limite de 10% da avaliação ou tudo por conta do comprador), aviso de gravame/penhora/indisponibilidade, matrícula, comarca, datas dos leilões, leiloeiro e edital.
- Nas duas páginas lidas não havia informação de ocupação. Provavelmente ela só aparece no edital ou na matrícula (fase 2).

## robots.txt

- `https://venda-imoveis.caixa.gov.br/robots.txt` devolve 404 (verificado em 12/12/2026): o site não publica regras para robôs. O bloqueio da página de detalhe vem só do Radware.

## Teste descartável: extensão do Chrome com aba de fundo (12/12/2026)

- Uma extensão mínima abriu 3 páginas de detalhe (imóveis de Porto Alegre que aceitam financiamento) em abas de fundo, num grupo recolhido, uma por vez e com 5 s de pausa. Ela lia o texto e fechava a aba.
- Resultado: 3 de 3 carregaram a página da Caixa, sem redirecionar para o anti-robô. Cerca de 2.400 a 2.500 caracteres de texto por página, 28 s no total.
- As palavras variam por imóvel: "gravame", "penhora" e "indisponibilidade" apareceram só em 1 dos 3, e "FGTS" só em 2. O texto traz dado específico do imóvel, não só um modelo fixo.
- Regras seguidas: navegação normal no Chrome do usuário, nada escondido, parada no primeiro sinal de anti-robô, só leitura.
- O código do teste fica em `spikes/`, fora do git, e não vira código do produto.
- 2ª rodada (4 imóveis, um por modalidade): 4 de 4 ok, mas levou 2 min 22 s. As abas ficaram paradas dentro do grupo recolhido até o usuário clicar no grupo; depois disso carregaram rápido. Conclusão provável: o Chrome não carrega abas de um grupo recolhido. A extensão de verdade deve usar um grupo aberto ou uma janela separada sem foco (a confirmar no plano da extensão).

### Links que a página de detalhe traz

- **Matrícula:** `/editais/matricula/RS/<id>.pdf`, com o id completado com zeros à esquerda até 13 dígitos (ex.: `0000010007591.pdf`). O servidor consegue montar esse endereço só com o CSV.
- **Edital:** só em Licitação Aberta e Leilão SFI, em `/editais/<código>.PDF` (ex.: `EL00540226CPARE.PDF`). O código não está no CSV; só a página de detalhe o revela.
- **Leiloeiro:** o botão "Dê seu lance" aponta para o site do leiloeiro (nos testes, dois domínios diferentes). Útil para a fase 3; o radar nunca dá lance.
- **Venda Online e Venda Direta Online:** "Regras da Venda Online" e "Formas de pagamento" abrem por JavaScript dentro da página; "Fazer uma proposta" fica fora do radar.
- **Fotos:** `/fotos/F<...>.jpg`, uma ou mais por imóvel.

### Edital em PDF

- Testado em 12/12/2026 com uma requisição HTTP simples: status 200, `application/pdf`, sem anti-robô (edital de Leilão SFI, 10 páginas, cerca de 1,2 MB).
- Diferente da matrícula, o edital tem **texto de verdade**, não imagem: dá para extrair sem OCR. A primeira página traz as datas e horários do 1º e do 2º leilão, o site do leilão e o leiloeiro.
- Fluxo possível: a extensão descobre o código do edital na página de detalhe e o servidor baixa e lê o PDF.

## Matrícula em PDF

- Endereço: `https://venda-imoveis.caixa.gov.br/editais/matricula/RS/<id>.pdf`. Testado em 12/12/2026 com uma requisição HTTP simples e User-Agent identificável: status 200, `application/pdf`, sem redirecionamento para o anti-robô.
- O arquivo testado (imóvel 1444420435134) tinha 5 páginas e cerca de 1,6 MB, só imagem escaneada. Ler o texto exige OCR (fase 2), mas baixar e guardar o PDF já funciona na v1.
- O link do edital só aparece na página de detalhe, que é bloqueada. Sem ela, o radar não descobre o endereço do edital sozinho.
- O que a matrícula traz: área, construção averbada, cadeia de donos, alienação fiduciária, consolidação da propriedade em nome da Caixa e qualquer penhora, gravame ou indisponibilidade averbada. É a fonte original desses ônus.
- O que ela não traz: quem paga condomínio e tributos, valor das dívidas, ocupação, formas de pagamento, datas do leilão e leiloeiro.
- A certidão testada foi emitida em 28/08/2026 e vale 20 dias úteis, então já estava vencida. Ela pode não mostrar averbações posteriores, o que reforça a recomendação de tirar uma matrícula atualizada antes de arrematar.
- Tesseract não está instalado na máquina (verificado em 12/12/2026).

## Impacto proposto no design (ainda não aprovado)

- Funil e caixa necessário usam só dados do CSV.
- O caixa necessário sempre reserva 10% da avaliação para dívidas (suposição conservadora).
- Cada imóvel que passa no funil mostra um checklist para o usuário conferir na página da Caixa: gravame, regras de condomínio e tributos, ocupação.
- O usuário anota o que confirmou, com data (anotações do E07 entram na v1.0).
