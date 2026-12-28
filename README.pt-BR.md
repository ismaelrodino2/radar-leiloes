# radar-leiloes

[English version](README.md)

Radar pessoal de imóveis da Caixa nos estados e nas cidades que você escolher. Ele coleta a lista, filtra com regras determinísticas, confere a fundo só os poucos imóveis que sobram e avisa por e-mail. Pode rodar inteiro na sua máquina ou se atualizar sozinho na nuvem, em planos grátis, com o computador desligado. É um projeto de estudo e de portfólio.

> Estudo e triagem, não assessoria jurídica nem financeira. Nada aqui substitui ler o edital, tirar a matrícula atualizada no cartório e consultar um profissional.

## 1. O problema

Quem investe em imóvel de leilão gasta horas, todo dia, abrindo o site e refazendo a mesma conta: quanto dinheiro precisa ter na mão (entrada, taxas, dívidas que ficam com o comprador) e se o imóvel tem alguma armadilha, como ocupação, penhora ou fração ideal. A maior parte da lista nunca caberia no caixa de quem está olhando, e o tempo vai embora nessa garimpagem. O radar faz essa triagem sozinho e mostra só o que cabe e passou nas regras de risco escolhidas pelo usuário.

## 2. O que o radar faz

O funil tem duas etapas, e a IA só entra no fim:

1. **Etapa 1, sobre a lista inteira.** Todo dia o radar baixa a planilha da Caixa, guarda cada versão e o histórico de cada imóvel, e aplica regras que são código comum: preço, cidade, área, tipo de venda e a conta do caixa necessário. Quem não cabe fica de fora, com o motivo guardado.
2. **Etapa 2, só em quem passou.** Com um clique no botão play da extensão do Chrome, o radar visita a página de cada sobrevivente, lê o texto e aplica as regras de risco (ocupação, financiamento, dívidas). Em seguida baixa a matrícula e o edital, e a IA lê a matrícula (ônus, cancelamentos, fração ideal, data da certidão), sempre citando o trecho de onde tirou cada coisa.

Para o usuário, aparecem três coisas:

- **O e-mail diário**, com o resumo do que mudou desde o último envio e o link de cada imóvel.
- **Um servidor MCP só de leitura**, local ou publicado com login, para um assistente de IA responder "quais imóveis cabem no meu caixa?" ou "quais preços caíram esta semana?".
- **A página do Radar**, aberta pela extensão. Ela tem uma lista em abas por estado (cabe no caixa, verificado pelo radar, red flag, fora do funil, saiu da lista, mais a aba "Quase passou" para quem reprovou por um motivo só, com quanto falta de caixa quando o motivo é o caixa), com o seletor "Ordenar por" (relevância, novos primeiro, menor caixa, maior desconto) e a chave "só novos", com preço, caixa necessário, sobra e motivo em cada linha, e uma tela de detalhe com o caixa decomposto, as red flags em vermelho, as regras conferidas, o histórico de preço e as anotações do usuário. Há também uma tela de configurações, com perfis (conservador, equilibrado, agressivo) e chaves para ligar e desligar cada regra.

A **nota de localização** ajuda a não perder tempo com imóvel em lugar ruim. Ela sai só de mapas públicos (OpenStreetMap, Censo 2022 do IBGE e a mancha da enchente de maio de 2024 da UFRGS), sem IA e sem lista pronta de "bairros ruins": comércio a até 1 km, renda do setor comparada com a da cidade, distância da favela ou comunidade urbana mais próxima, se alagou em 2024, se o setor é rural e se a cidade é procurada. Cada sinal aparece com o número medido e quanto somou ou tirou. A nota entra no funil (regras "lugar que você evita" e "localização fraca") e aparece na lista e no detalhe, mas ainda é **provisória**: a calibração com lugares de referência do autor (`radar mapas calibrar`) não foi feita, e a tela avisa isso. O ponto de cada imóvel vem do Nominatim, o geocodificador do OpenStreetMap, com no máximo uma consulta por segundo e cada endereço consultado uma vez só. Os mapas são carregados por estado (setores, renda, favelas, comércio e dados da cidade); a enchente existe só para o RS. Quando o IBGE não responde, o Radar usa as cópias desses dados que o IPEA publica no GitHub (geobr e censobr) e volta ao original quando o IBGE responde de novo. Mapas: © colaboradores do OpenStreetMap (ODbL), também nos pontos do Nominatim; IBGE, Censo 2022; IPH/UFRGS (CC BY 4.0); IPEA (geobr, censobr).

Na lista, a alternância **Tabela | Mapa** mostra cada imóvel com endereço medido como um ponto (Leaflet com o mapa do OpenStreetMap, sem Google e sem chave): verde para quem passou na etapa 1, vermelho para red flag, cinza para o resto e vazado quando o endereço só foi achado pela rua. Quem não tem ponto fica numa lista ao lado; nenhum ponto é inventado.

A coleta pode rodar sozinha em **ciclo diário**. Quando os estados fecham, sai o e-mail diário; se um estado não atualizou até as 10h, o e-mail sai assim mesmo e diz qual ficou de fora. Há dois jeitos:

- **Na nuvem** (`.github/workflows/ciclo.yml`): o GitHub Actions lê uma [cópia pública diária da lista](https://github.com/xnetinho/caixa-imoveis) e grava num Postgres hospedado, três vezes por dia, com o computador desligado. O radar avisa se a lista ficar três dias úteis sem mudar.
- **Na sua máquina** (`radar ciclo`, agendado pelo `scripts/agendar_ciclo.ps1`): direto da Caixa, um estado por rodada, de 2 em 2 horas, de madrugada, para não pedir tudo de uma vez. O computador e o contêiner do banco precisam estar ligados.

Uma imagem da página do Radar ainda não está no repositório: ela mostraria dados reais, e este repositório é público.

## 3. Arquitetura

```
┌────────────────── Nuvem (opcional, planos grátis) ──────────────────┐
│ GitHub Actions: ciclo diário (lista → histórico → local → e-mail)   │
│ Servidor MCP publicado: só leitura, com login                       │
│ Neon: Postgres + PostGIS, o mesmo banco que o PC usa                │
└─────────────────────────────────────────────────────────────────────┘
                                  ▲
                                  │ TLS, certificado conferido
┌────────────── Servidor (Python, na máquina do usuário) ─────────────┐
│ funil · fila de visitas · API HTTP local (FastAPI)                  │
│ baixa matrícula e edital · IA (OCR + fluxo LangGraph) · backup      │
│ também roda o ciclo inteiro sozinho, com o Postgres no Docker       │
└─────────────────────────────────────────────────────────────────────┘
                                  ▲
                                  │ HTTP em localhost, com token
┌────────────── Extensão do Chrome (Manifest V3, React) ──────────────┐
│ popup: play, andamento, "abrir o Radar"                             │
│ página do Radar: início, lista/mapa, detalhe, configurações, notas  │
│ worker: pega a fila, abre abas de fundo, lê o texto, devolve        │
└─────────────────────────────────────────────────────────────────────┘
```

O banco é um Postgres (driver `pg8000`), no Docker Compose ou hospedado. A API roda sempre na máquina do usuário e só escuta em `127.0.0.1`, protegida por um token local. O servidor fica em `backend/` e se divide em camadas:

- `core`: regras e domínio puros (caixa necessário, regras do funil, estados, nota de confiança, métricas de avaliação). Não importa framework, banco, HTTP nem IA.
- `adapters`: tudo que toca o mundo (CSV e páginas da Caixa, banco, PDF, OCR com Tesseract via Docker, e-mail, IA).
- `servicos`: casos de uso que ligam `core` e `adapters`.
- `api`: HTTP (FastAPI).
- `cli`: comandos do dia a dia (`python -m radar ...`).
- `mcp`: o servidor MCP, somente de leitura. O `mcp/hospedado.py` é a entrada da versão publicada.

A extensão é fina: só leva o texto da página ao servidor. Quem decide o que é red flag é o `core`, testado em Python.

**A regra da IA:** ela só roda no fim do funil, sobre os imóveis que passaram na etapa 1, nunca sobre a lista inteira. LangChain e LangGraph ficam só em `adapters/ia/`, atrás da interface `DocumentAnalyzer`; nenhum outro módulo os importa.

## 4. Decisões técnicas e por quê

- **Extensão com botão play, em vez de navegador sem tela.** O site da Caixa tem proteção contra robô. Em vez de disfarçar automação, o radar usa o Chrome do próprio usuário, com uma aba de fundo por vez e um clique humano para começar. Se o site pedir confirmação de que é humano, o imóvel fica "não verificado" e o radar não tenta passar.
- **Fila calculada.** Quem precisa de visita é decidido na hora, a partir do que já se sabe (passou na etapa 1, visita velha, pedido de nova verificação), sem tabela de tarefas para ficar fora de sincronia.
- **Estados calculados na leitura.** O estado de cada imóvel não é gravado: sai das preferências, dos switches e dos dados no momento de mostrar. Mudar uma regra recalcula tudo sem nova coleta.
- **Checagem de trecho contra alucinação.** O modelo precisa citar o trecho da matrícula de onde tirou cada ônus. O código confere se o trecho existe no texto, se o cancelamento está ligado ao ato certo e se a palavra do tipo aparece. O que não confere vira "não verificado" e aparece assim para o usuário.
- **Confiança calculada pelo código.** A nota de 0 a 1 de cada leitura sai de uma função pura no `core`: perde pontos por ônus que não confere com o texto, fração ideal sem trecho que confira, OCR ruim e data da certidão duvidosa. O modelo nunca dá nota a si mesmo.
- **Local primeiro, API só quando a confiança é baixa.** A leitura começa num modelo local (Ollama, só CPU, devagar mas sem custo e sem o texto sair da máquina). Se a nota fica abaixo do limiar, ou se o modelo local falha, e o usuário liberou o uso externo, um fluxo LangGraph chama um modelo mais forte uma única vez e fica com a análise de nota maior. Sem a liberação, fica a leitura local com a nota registrada e a tela avisa "confira no PDF".
- **Anonimização antes de sair da máquina.** Um modelo externo só é aceito com `RADAR_IA_PERMITE_EXTERNO=true`, e o texto vai anonimizado (CPF, CNPJ, RG, nomes depois de marcadores conhecidos e qualquer sequência longa de dígitos viram rótulos; uma última checagem, independente da anonimização, segura o envio se ainda sobrar algo com cara de CPF ou CNPJ). Um nome solto, sem marcador, pode escapar; por isso é opt-in.
- **LangSmith só para a avaliação opcional.** O tracing automático é recusado (manda prompts para fora). O único uso permitido é `ia avaliar --langsmith`, que envia um dataset anonimizado e as métricas, e recusa o envio de qualquer documento em que ainda caiba um padrão de CPF ou CNPJ.
- **Mapas no PostGIS, conversão em container.** As consultas de distância e de "ponto dentro de polígono" rodam no banco, e o GDAL roda num container: nenhuma biblioteca de geometria com DLL própria no Windows. A distância é em linha reta (1 km para o comércio), e o `core` só recebe números, então um motor de rotas pode entrar depois sem mexer na nota.
- **IPEA como reserva do IBGE.** O FTP do IBGE às vezes fica dias fora do ar. As cópias do IPEA entram só nessa hora e saem quando o original volta.
- **Nominatim no lugar do CNEFE.** Os endereços do CNEFE dariam o ponto exato do número, mas, com quatro estados, levariam o banco de 1 GB para uns 9 GB. O Nominatim acha o número ou a rua, com um pouco menos de precisão, e o banco fica pequeno para o deploy. A URL é configurável, para trocar depois por um Nominatim próprio. O Parquet da cópia é lido com `pyarrow`; a geometria continua no PostGIS.
- **A nuvem nunca acessa a Caixa.** A Caixa recusa os servidores do GitHub (HTTP 403), e o radar não tenta contornar: a nuvem lê a cópia pública, e o que depende da própria Caixa (as matrículas, ou a lista se a cópia parar) fica na máquina do usuário.
- **Um gravador por vez.** O computador e o GitHub Actions gravam no mesmo banco, então uma trava de sessão do Postgres (advisory lock) faz o segundo sair sem mexer em nada.
- **Privilégio mínimo no MCP publicado.** Ele conecta com um usuário do banco que só lê as tabelas necessárias, e o login da hospedagem barra as outras pessoas.
- **Registro público, dados privados.** Os registros do GitHub Actions são públicos aqui, então a rodada na nuvem só imprime estado, resultado e contagens.
- **TDD e arquitetura em camadas.** Primeiro o teste, visto falhando; os testes nunca chamam modelo nem Tesseract de verdade e usam textos sintéticos escritos à mão.
- **CI e pre-commit.** Há workflows do GitHub Actions para o backend (ruff, format, mypy e pytest com Postgres) e para a extensão, e um `pre-commit` com ruff.

## 5. Resultados da avaliação de IA

O comando `ia avaliar` compara modelos na leitura de matrículas rotuladas à mão, em acerto, tempo e custo. **A avaliação ainda não foi rodada**, porque depende de rótulos que só o dono do projeto pode fazer, lendo matrículas reais que não vão para o repositório. Por isso a tabela abaixo está sem números, e nenhum número será inventado aqui. O passo a passo está em [`docs/avaliacao-ia.md`](docs/avaliacao-ia.md).

| Modelo | Documentos | Erros | Precisão (ônus) | Revocação (ônus) | Acerto da fração ideal | Acerto da data | Tempo médio (s) | Custo (US$) | Escaladas |
|---|---|---|---|---|---|---|---|---|---|
| a preencher | | | | | | | | | |

Quando rodar, só entram números nesta tabela, nunca texto de matrícula. Na avaliação, cada modelo lê sozinho (sem o fluxo de escalada), então "Escaladas" fica em 0.

## 6. Como rodar

- Servidor, banco, comandos e IA: [`backend/README.md`](backend/README.md).
- Extensão do Chrome e página do Radar: [`extension/README.md`](extension/README.md).
- Variáveis de ambiente: [`.env.example`](.env.example).
- Decisões de produto e regras de negócio: [`docs/contexto-projeto.md`](docs/contexto-projeto.md) e a spec em `docs/superpowers/specs/`.

## 7. Limites e aviso

O radar é estudo e triagem, não assessoria jurídica nem financeira. "Verificado pelo radar" nunca quer dizer "perfeito": ocupação, matrícula atualizada no cartório e valor de mercado continuam com o usuário, e a tela lista isso.

O que o radar nunca faz, mesmo que fosse possível:

- dar lance, se habilitar, pagar, aceitar termos ou fazer login em nome do usuário;
- disfarçar automação para passar por um anti-robô, ou resolver um desafio de "confirme que é humano";
- mostrar dado de imóvel que não veio da fonte, ou chutar um campo que a fonte não deu;
- rodar IA sobre a lista inteira.

Por enquanto cobre só a Caixa (você escolhe os estados e as cidades da lista do IBGE; os mapas de localização são carregados por estado, e o autor usa RS, SC, SP e MG; a mancha da enchente existe só para o RS), e é para uma pessoa só: não há multiusuário. A API da página do Radar, o download das matrículas e a IA continuam na máquina de quem usa; só o ciclo diário, o banco e o servidor MCP podem ficar na nuvem. Num fork, a rodada na nuvem fica desligada até ser configurada.

## Licença

[MIT](LICENSE).
