# Visual do Radar: oportunidade em destaque — design

- **Data:** 14/12/2026
- **Status:** o que está marcado **(autor)** foi decidido pelo autor na conversa de 14/12/2026; o resto é **[proposta]**, decisão de quem escreveu a spec, e pode ser trocado.
- **Mockups da conversa:** `.superpowers/brainstorm/` (fora do git): `vitrine-achado-v2.html`, `sem-foto.html`, `detalhe.html`, `extensao.html`.

## 1. Por que

Hoje a página do Radar e a extensão estão cruas: tudo preto, branco e cinza, tudo com o mesmo peso. A lista é uma tabela de 8 colunas; o detalhe tem uns 12 cartões iguais abertos; a janelinha da extensão e as Opções nem usam o shadcn (botões do navegador); a extensão não tem ícone.

O autor quer abrir o Radar e **sentir novidade, "dopamina"** **(autor)**. O que anima é **oportunidade: algo barato e bom** **(autor)**. O visual existe para isso: bater o olho e achar a oportunidade, e saber o que mudou desde a última vez.

## 2. Objetivos, não objetivos, antiobjetivos

**Objetivos**

1. A tela inicial abre com **os melhores agora** e **as novidades desde a última visita** em destaque **(autor)**.
2. O detalhe responde de cara, nesta ordem: **localização, vale mesmo?, entrada, financiamento**, e mostra red flag e se o imóvel bate com as preferências **(autor)**.
3. O ícone da extensão mostra **o número de oportunidades novas** **(autor)**.
4. Todas as telas (página do Radar, janelinha, Opções) com o mesmo estilo.

**Não objetivos**

- Foto de rua (Street View ou parecido): pago, precisa de chave, pesado **(autor)**.
- Parcelamento: não existe na fonte **(autor)**.
- Modo escuro, celular, animações elaboradas **[proposta]**.
- Mudar o que Configurações, Lugares evitados e Opções fazem: só o visual muda **[proposta]**.
- E-mail diário: fica como está **[proposta]**.

**Antiobjetivos** (falhou, mesmo que funcione)

- Oportunidade em vermelho, ou vermelho para algo que não é risco.
- A página decidindo o que é "melhor" ou "novo": a regra é do servidor.
- Inventar dado: sem foto, sem valor de mercado, sem parcelamento, a tela diz que não tem; nunca preenche.
- O visual depender de foto: a maioria dos imóveis não tem **(autor)**.
- O número do ícone virar ruído: ele conta só oportunidades novas, não toda mudança.

## 3. Restrições (do `AGENTS.md`)

- Base shadcn/ui + Tailwind v4 que já existe; nenhuma biblioteca visual nova.
- Vermelho (`destructive`) só para risco (red flag, alertas, "cabe só pela folga", localização fraca) e erros de validação.
- A página não calcula regra de negócio; dinheiro chega como texto e é só formatado.
- Toda análise mostra "Estudo e triagem, não assessoria jurídica nem financeira." (já está no rodapé da página; entra também na janelinha).
- Nunca inventar dado de imóvel.
- TDD no backend e no frontend.

## 4. Abordagens

1. **Tudo de uma vez:** um pacote só com servidor, telas e extensão. Muito para revisar junto; o autor demora a ver resultado.
2. **Visual primeiro, novidades depois:** recolorir e reorganizar com o que a API já manda. Fica bonito rápido, mas o que dá "dopamina" (melhores, novidades, número no ícone) vem por último.
3. **Dopamina primeiro, depois o resto.** **Escolhida** (o autor deixou o "como" com quem escreveu a spec e aceitou esta):
   - **Etapa 1:** servidor sabe o que é novo e quem são os melhores; tela inicial nova; número no ícone; cor e tipografia base.
   - **Etapa 2:** detalhe com as 4 respostas, janelinha nova, ícone desenhado, mesmo estilo em Configurações, Lugares evitados e Opções.

Trocar o shadcn por outra biblioteca foi descartado: refaz o que existe e quebra a regra do `AGENTS.md` sem ganho.

## 5. Identidade visual [proposta, aprovada nos mockups]

- **Verde é a cor do Radar e da oportunidade.** Tokens novos no `index.css`, ao lado dos do shadcn: `--marca` (verde esmeralda, ~`#059669`), `--marca-forte` (~`#064e3b`), `--marca-suave` (~`#d1fae5`) e `--marca-texto` (~`#065f46`), com `--color-*` no `@theme inline`. O resto continua no neutro.
- **Destaque** = gradiente de `--marca-forte` para `--marca`, texto branco, sombra verde suave.
- **Números grandes** com `tabular-nums` e peso forte (800). Dinheiro é a estrela do cartão.
- **Selos (pílulas):** "NOVO" (verde cheio), "▼ caiu 12%" (verde suave), "red flag" (borda vermelha).
- **Marca no topo:** "Radar" seguido de um ponto verde.
- **Letra:** a do sistema (nada baixado da internet).
- **Movimento:** só uma entrada suave dos cartões de destaque, desligada com `prefers-reduced-motion`.
- O `AGENTS.md` troca "tema neutro" por "tema neutro com verde como cor da marca e da oportunidade; vermelho só para risco".

## 6. Etapa 1: o servidor sabe o que é novo e quem são os melhores

### 6.1 "Última visita" ao Radar [proposta]

- O servidor guarda quando a página do Radar foi aberta (tabela nova, por exemplo `aberturas_radar`; o nome é do construtor, mas **não** pode ser "visitas", que já são as visitas da extensão às páginas da Caixa).
- **Novidades** = o que mudou desde a **abertura anterior**.
- Uma abertura só conta como nova se vier **30 minutos ou mais** depois da última que contou. Assim, recarregar a página não apaga as novidades que você ainda está olhando.
- Primeira abertura de todas (sem anterior): novidades das últimas 24 horas.
- O servidor guarda **duas marcas**: a **última abertura de qualquer tipo** (toda abertura atualiza) e a **marca das novidades** (só a abertura que conta, pela regra dos 30 minutos). A página mostra as novidades contra a marca das novidades anterior; o número do ícone (6.4) conta contra a última abertura de qualquer tipo. Assim o número sempre zera ao abrir o Radar, mesmo numa abertura que não conta. **[decisão de quem escreveu a spec, depois da revisão]**

### 6.2 O que é novidade [proposta]

Entre os imóveis que **passaram na etapa 1** (não `fora_do_funil`, não `saiu_da_lista`), desde a abertura anterior:

- `novo`: evento `entrou` no histórico;
- `voltou`: evento `voltou`;
- `caiu`: o preço atual é menor que o preço no começo da janela (a mesma lógica de `_quedas_na_janela` do resumo do e-mail; quem voltou a subir sai). Vem com o percentual da queda, como texto.

Se valerem dois, o primeiro da ordem `novo`, `voltou`, `caiu` ganha.

Red flag pode ser novidade: aparece com o selo vermelho.

### 6.3 Quem são os melhores [proposta, critério aceito pelo autor]

- Só entra: estado `verificado` ou `cabe_no_caixa`, **sem** `so_pela_folga` e **sem** `localizacao_fraca` (os dois são risco, ficam vermelhos).
- Ordem: **maior sobra** **(autor: "o barato que deixa mais no bolso é melhor")**. Empate: maior nota de localização (sem nota fica por último), depois maior desconto, depois número.
- **Os 3 primeiros** são "os melhores agora". Não precisam ser novidade (o topo nunca fica vazio); se forem, levam o selo.
- A regra mora no `core` (função pura, com teste), para trocar depois sem mexer na tela.

### 6.4 Oportunidade nova (o número do ícone) [proposta]

**Oportunidade nova** = novidade (6.2) que também poderia entrar nos melhores (6.3): passou, sem red flag, sem folga, sem localização fraca. O número do ícone e o "3 oportunidades novas" da janelinha contam só essas.

### 6.5 API [proposta; nomes e formato finais são do construtor]

- **Lista (`GET /imoveis`) e detalhe** ganham, por imóvel: `novidade` (`"novo" | "voltou" | "caiu" | null`) e `queda_percentual` (texto ou `null`), calculados contra a abertura anterior.
- **Início:** uma rota que a página chama ao abrir. Ela registra a abertura (com a regra dos 30 minutos) e devolve `desde` (a abertura anterior), `melhores` (até 3 itens no formato da lista) e `novidades` (itens no formato da lista, fora os que já estão nos melhores). Abrir altera o estado, então é `POST`.
- **Contagem para o ícone:** uma rota `GET` que **não** registra abertura e devolve `oportunidades_novas` (número) e `melhor` (cidade, UF e sobra da melhor oportunidade nova, ou `null`).
- `fotos` entra no item da lista (as da última visita `ok`, como no detalhe), só para a miniatura opcional. Sem foto, lista vazia.

### 6.6 Tela inicial [proposta, aprovada no mockup `vitrine-achado-v2.html` + `sem-foto.html`]

De cima para baixo:

1. **Os melhores agora.** O nº 1 é grande e ocupa mais espaço; o 2 e o 3 são menores, ao lado. Cada cartão em verde (gradiente) abre com a **sobra em letra bem grande** ("R$ 38 mil" e, embaixo, "de sobra no seu caixa"). Depois vêm cidade – UF e bairro, e por fim preço, desconto e nota de localização. O desconto segue a seção 7.3. Selo "NOVO" ou "▼ caiu X%" quando houver. Se tiver foto, ela aparece só como miniatura no canto; sem foto, nada no lugar. Com menos de 3 elegíveis, mostra os que houver; com nenhum, uma frase calma ("Nenhum imóvel passou em tudo agora.").
2. **Novidades** ("desde a sua última visita, em [data]"). Cartões brancos, menores, em grade de 3, com o mesmo número em destaque (sobra) e os selos. Os com red flag mostram o selo vermelho. Sem novidade: "Nada novo desde [data]." Esta seção some nos filtros de estado (6.7).
3. **Todos os imóveis.** É a lista atual (abas por estado, "só acompanhados", botão de e-mail), redesenhada como linhas compactas e mais apagadas: cidade – UF e bairro, preço, sobra, desconto, nota, selo de estado, red flags e motivos. Clicar abre o detalhe.

Toda a informação que a tabela de hoje mostra continua acessível; só fica mais leve. Os textos de aviso que hoje vão junto ("desconto sobre a avaliação do banco…", "o lance final pode ser maior", "cabe só pela folga") continuam, menores.

### 6.7 Filtros [proposta]

As abas de estado e o "só acompanhados" filtram só a seção "Todos os imóveis". Os melhores e as novidades ficam sempre no topo da aba "Todos" e somem nas outras abas, para o filtro não parecer quebrado.

### 6.8 Número no ícone da extensão (Etapa 1) [proposta; o número foi aprovado pelo autor]

- O service worker consulta a contagem (6.5) a cada **30 minutos** (`chrome.alarms`; permissão `alarms` no manifesto), quando a rodada termina e quando a extensão sobe.
- Badge verde (`--marca`) com o número; vazio quando é zero.
- Quando a página do Radar abre, ela registra a abertura; o worker consulta de novo e o número some.
- Servidor fora do ar ou sem token: badge vazio, sem erro. A janelinha e as Opções já dizem quando o servidor está fora.
- **O "!" de hoje vence o número.** Quando a rodada termina num desafio da Caixa, o worker põe "!" (como já faz hoje). Enquanto ele estiver lá, a consulta da contagem não troca o texto do badge. O "!" sai quando a próxima rodada começa (como hoje), e aí o número volta. A cor do badge com "!" não é verde: fica a cor padrão do Chrome, como hoje. **[decisão de quem escreveu a spec, depois da revisão]**

## 7. Etapa 2: detalhe, janelinha, ícone e o resto

### 7.1 Detalhe do imóvel [proposta, aprovada no mockup `detalhe.html`, sem a foto grande]

De cima para baixo:

1. "← Imóveis".
2. **Faixa vermelha de red flag**, só quando houver: cada red flag com a origem (o que já aparece hoje), e os alertas logo abaixo.
3. **Cabeçalho:** selos (NOVO / caiu X% e "✓ bate com o que você pediu" quando o imóvel passou em todos os filtros da etapa 1), cidade – UF em título, bairro, endereço, modalidade e número, **preço grande** com o rótulo da API (e o aviso do lance mínimo, quando for o caso), e os botões: acompanhar, página da Caixa ↗, Google Maps ↗, verificar de novo (quando `pode_verificar`). O selo de estado também fica aqui.
4. **As 4 respostas, lado a lado, nesta ordem** **(autor)**. Os 4 cartões são **neutros**; o vermelho entra só no risco que a API já marca. **Nenhum cartão fica verde:** decidir que uma resposta é "boa" seria uma regra nova (um corte de nota ou de desconto), e o verde fica para o que o servidor já escolheu como oportunidade (os melhores e as novidades). O mockup `detalhe.html` mostrava cartões verdes; isto o substitui. **[decisão de quem escreveu a spec, depois da revisão]**
   - **Localização:** nota (+6), "localização fraca" em vermelho quando a API marca, e "provisória" quando for. Embaixo, o `texto_precisao` da API. **Não há frase do tipo "boa":** ela pediria um corte novo, e o mockup a inventou. Sem nota, aparece só o `texto_precisao`.
   - **Vale mesmo?:** com valor de mercado anotado, o **desconto real** em grande e, embaixo, "sobre o valor de mercado que você anotou (R$ X)", seguido do desconto da Caixa pequeno. Sem valor anotado, o desconto da Caixa em grande, com "sobre a avaliação do banco", e um link "anotar o valor de mercado" que leva ao campo na aba Preço.
   - **Entrada:** o caixa necessário em grande e "sobra R$ X no seu caixa" embaixo ("cabe só pela folga" em vermelho, quando for). As parcelas ficam na aba.
   - **Financiamento:** "aceita" ou "não aceita", vindo da fonte. Quando as preferências dizem que você financia, aparece também "você financia N%"; o cartão fica vermelho só quando a regra `nao_aceita_financiamento` aparece nos `red_flags` ou nos `alertas` que a API já manda. A página não compara nada por conta própria.
5. **Abas** com o resto, sem perder nada do que existe hoje: **Por que** (por que interessa / por que não passou / o que continua com você), **Preço e caixa** (preço, desconto, valor de mercado editável, parcelas do caixa, sobra), **Localização** (a nota aberta, sinal por sinal, e os botões "nunca mais"), **Regras**, **Leilão e documentos**, **Histórico de preço**, **Anotações**, **Fotos** (só aparece com foto).

**API (Etapa 2):** o detalhe ganha `aceita_financiamento` (bool, da fonte), `financiamento_preferido` (o percentual das preferências como texto, ou `null` quando não financia) e `passou_na_etapa1` (bool). A página não deduz nada disso de textos nem de `motivos`.

### 7.2 Janelinha da extensão [proposta; o autor deixou com quem escreveu a spec]

Mockup `extensao.html`: marca no topo; bloco verde com "N oportunidades novas" e "a melhor: Cidade – UF, sobra R$ X" (da contagem de 6.5; some quando é zero ou quando o servidor está fora); botão principal "abrir o Radar"; "▶ verificar fila" (desligado durante a rodada); barra de progresso "N de M visitados" durante a rodada; mensagem do fim da rodada; rodapé com o aviso completo de triagem e o link "Opções". Passa a usar os componentes shadcn e o mesmo CSS da página.

### 7.3 Desconto nos cartões [proposta]

Com valor de mercado anotado: "desconto real X%". Sem valor anotado: "X% abaixo da avaliação". Vale para a tela inicial e para o detalhe, e os dois números vêm da API.

### 7.4 Ícone [proposta]

Uma casinha com um ponto de radar, branca sobre um quadrado verde de cantos arredondados (o desenho do mockup). Vira PNG em 16, 32, 48 e 128 px em `extension/public/icons/`, com `icons` e `action.default_icon` no manifesto. O jeito de gerar os PNGs é do construtor, sem `.exe` do Windows (dá, por exemplo, com o Playwright que já é dependência).

### 7.5 Configurações, Lugares evitados e Opções [proposta]

Mesmos campos e comportamento; ganham os tokens, o espaçamento e os componentes novos (títulos de seção, cartões, botões). As Opções passam a usar shadcn (`Input`, `Button`, `Label`) e o CSS da página.

## 8. O que fica para o construtor

- Nomes de tabela, rotas, campos e migração (respeitando 6.1 e 6.5).
- Divisão em componentes (por exemplo `CartaoDestaque`, `CartaoNovidade`, `LinhaImovel`, `Resposta`) e onde ficam.
- Valores exatos de cor em `oklch`, espaçamentos e tamanhos, partindo dos mockups.
- Como gerar os PNGs do ícone.
- Atualizar os testes (unitários e e2e) que dependem dos textos e da estrutura de hoje, sem enfraquecer o que eles conferem (avisos, vermelho só para risco, links seguros).
- `.superpowers/` entra no `.gitignore`.

## 9. Pronto quando

- **Etapa 1:** ao abrir o Radar, aparecem os 3 melhores (pela sobra) e as novidades desde a abertura anterior; recarregar logo em seguida não apaga as novidades; o ícone mostra o número de oportunidades novas e zera depois de abrir o Radar; testes do backend (ruff, format, mypy, pytest) e da extensão (test, typecheck, lint, e2e) passando localmente (o CI está desligado).
- **Etapa 2:** o detalhe mostra a faixa de red flag, o cabeçalho, as 4 respostas na ordem e as abas sem perder nenhuma informação de hoje; janelinha, ícone, Configurações, Lugares evitados e Opções no estilo novo; `AGENTS.md` atualizado (seção 5); os mesmos comandos passando.
