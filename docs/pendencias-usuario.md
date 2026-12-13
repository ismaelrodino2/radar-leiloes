# Pendências que só você pode fazer

Feitas à noite, sem você. Cada item tem o comando exato. Rode os comandos no PowerShell, na pasta da worktree:

```powershell
cd C:\Users\User\radar-leiloes\.claude\worktrees\feat-plan-2-database-history-a3514a
```

## Plano 5 (API e extensão)

- [x] **Recarregar a extensão no Chrome** (mudou nesta noite). Primeiro gere o build: *(Feito em 13/12/2026.)*
  ```powershell
  cd extension; npm run build; cd ..
  ```
  Depois abra `chrome://extensions`, ache "Radar" e clique no botão de recarregar (a setinha redonda).
- [ ] **Porta 8765 ocupada:** tem um `radar api` rodando no seu PC. Se quiser usar a API pelo Docker, feche esse primeiro, e depois rode:
  ```powershell
  docker compose --profile api up -d --build
  ```

## Plano 6 (matrícula e edital)

- [ ] **Reiniciar o `radar api`** que está rodando no seu PC (ele roda o código antigo). Feche a janela dele e abra de novo:
  ```powershell
  cd backend; uv run python -m radar api
  ```
- [ ] **Testar um edital de verdade:** no Chrome, rode o ▶ da extensão com um imóvel de **Leilão SFI** na fila. Depois:
  ```powershell
  cd backend; uv run python -m radar documentos NUMERO_DO_IMOVEL
  ```
  Esperado: datas do 1º e 2º leilão, site e leiloeiro (ou "não encontrado no edital").
- [x] **Conferir um PDF de matrícula real:** com o seu caixa de R$ 20.000, nenhum imóvel passa na etapa 1, então nenhuma matrícula foi baixada. Quando algum passar, rode `uv run python -m radar matriculas` e abra um PDF em `dados\caixa\matriculas\`. *(13/12/2026: 1 matrícula baixada com o caixa subido por um tempo; o caixa voltou para R$ 20.000. Falta só abrir o PDF em `dados\caixa\matriculas\`.)*
- [ ] **Decidir sobre números reais no repositório:** o documento `docs/produto/recon-caixa-2026-12-12.md` (já enviado ao GitHub) cita dois números reais de imóvel. Se quiser apagar, é preciso editar esse arquivo e, para sumir do histórico, reescrever commits. Eu não mexi.

## Plano 7 (página do Radar)

- [x] **Usar a página do Radar no Chrome.** Antes: reinicie o `radar api` (item do plano 6) e gere o build da extensão (`cd extension; npm run build`). Recarregue a extensão em `chrome://extensions` e clique em "abrir o Radar" no popup. Roteiro: *(Feito em 13/12/2026: a lista abre pelo link do e-mail.)*
  1. A lista mostra os mesmos imóveis do `radar funil`.
  2. Abra o detalhe de um imóvel: confira o caixa decomposto e as pendências. Se tiver matrícula baixada, clique para abrir o PDF.
  3. Anote "desocupado" com a data de hoje: a pendência de ocupação some.
  4. Ponha um valor de mercado 10% acima da avaliação: o "desconto real" aparece ao lado do desconto da Caixa. Digite só o número, do jeito brasileiro, sem "R$": `250.000` ou `250.000,00` (vírgula nos centavos). Ao lado do campo aparece "R$ 250.000,00" para você conferir; `2.5` ou `250.000.00` dão erro.
  5. Em Configurações, ponha caixa `30.000` (ou `30.000,00`) **sem salvar**: ao lado aparece "R$ 30.000,00", o contador muda, a lista não.
  - Eu já conferi a API com os seus dados reais (lista, detalhe, simulação e token). Falta ver a tela.

## Plano 8 (e-mail)

Eu não pude testar estas três coisas à noite (não tenho navegador de verdade, e-mail de verdade nem o Agendador). Faça na ordem.

- [x] **a) Testar o link `radar.localhost`.**
  1. Gere o build e recarregue a extensão:
     ```powershell
     cd extension; npm run build; cd ..
     ```
     Depois abra `chrome://extensions`, ache "Radar" e clique na setinha redonda de recarregar.
  2. Numa aba nova do Chrome, digite `http://radar.localhost/` e dê Enter.
  - Esperado: abre a página do Radar (a lista de imóveis).
  3. O teste que vale é o clique no e-mail, porque o link de verdade sai do Gmail. Depois do passo b (SMTP configurado), mande um resumo: `cd backend; uv run python -m radar email diario`. Abra esse e-mail no Chrome (Gmail na web) e clique em "Abrir o Radar". (O `email teste` do passo b não tem esse link.)
  - Esperado: abre a página do Radar numa aba do Chrome.
  - Feito em 13/12/2026: no primeiro teste o Chrome bloqueou a página (`ERR_BLOCKED_BY_CLIENT`), porque o clique vinha do webmail. Agora quem abre o Radar é a extensão (veja `extension/README.md`). Falta só repetir o clique.
  - Se não abrir: me avise que falhou, que eu faço a troca. A troca é tirar a regra (`extension/public/regras.json`) e a permissão do manifesto, e deixar `RADAR_LINK_RADAR=` vazio no `.env`. Daí o e-mail só diz "clique no ícone do Radar no Chrome".
- [x] **b) Configurar o e-mail de verdade (SMTP) e mandar um teste.** *(Feito em 13/12/2026: Gmail como remetente, Hotmail como destinatário.)*
  1. Crie uma "senha de app". É uma senha só para o radar, diferente da sua senha normal. No Gmail: entre na sua conta Google, ligue a "verificação em duas etapas" e procure "Senhas de app"; crie uma chamada "radar" e copie as 16 letras. No Outlook: em "Segurança" da conta Microsoft, ligue a verificação em duas etapas e crie uma "senha de app".
  2. No `.env` (copie as linhas de `.env.example`), preencha, por exemplo para o Gmail:
     ```
     RADAR_NOTIFICADOR=smtp
     RADAR_SMTP_HOST=smtp.gmail.com
     RADAR_SMTP_PORTA=587
     RADAR_SMTP_USUARIO=seu-email@gmail.com
     RADAR_SMTP_SENHA=a-senha-de-app
     RADAR_EMAIL_REMETENTE=seu-email@gmail.com
     RADAR_EMAIL_DESTINATARIO=seu-email@gmail.com
     ```
     No Outlook o servidor é `smtp-mail.outlook.com`, porta 587.
  3. Mande o teste:
     ```powershell
     cd backend; uv run python -m radar email teste
     ```
  - Esperado: chega o e-mail "Radar: teste de envio" na caixa de entrada, e também no celular. Ele é só um teste do envio, sem imóveis nem links; o resumo com os links da Caixa é o do passo a.3.
  - Se falhar: o comando diz o erro (sem mostrar a senha). O `email teste` não entra em `radar envios`; só o diário e o botão entram. Erro de senha quase sempre é senha de app errada ou a verificação em duas etapas desligada.
- [x] **c) Agendar o envio das 07:00.** Na raiz da worktree: *(Feito em 13/12/2026 e testado com a tarefa rodando sozinha. ATENÇÃO: a tarefa aponta para a worktree; depois do merge, rode o script de novo na pasta principal.)*
  ```powershell
  powershell -ExecutionPolicy Bypass -File backend\scripts\agendar-email.ps1
  ```
  No dia seguinte, confira:
  ```powershell
  cd backend; uv run python -m radar envios
  ```
  - Esperado: um envio perto das 07:00, com ok. O PC precisa estar ligado e você logado.
  - Se não aparecer: abra o "Agendador de Tarefas" do Windows e veja o resultado da tarefa do radar.
- **d) Enquanto o SMTP não estiver configurado**, o radar não manda nada: cada e-mail vira um arquivo `.eml` em `dados/emails/`. Para ver um agora: `cd backend; uv run python -m radar email diario`. O comando diz onde gravou (`e-mail gravado em ...\emails\<arquivo>.eml`); abra com duplo clique (Outlook) ou arrastando para o navegador. Esses `.eml` têm o próprio marco: quando você ligar o SMTP, o primeiro e-mail de verdade cobre as últimas 24 horas, mesmo que você tenha gerado `.eml` antes.

## Plano 9 (IA na matrícula)

Eu não pude rodar a IA de verdade à noite: o Tesseract e o Ollama não estão instalados. Faça na ordem.

**Antes de tudo:** hoje, com o seu caixa de R$ 20.000, nenhum imóvel passa na etapa 1. Então nenhuma matrícula foi baixada e o `ia analisar` não tem nada para ler. Ajuste o caixa ou o perfil (página do Radar, em Configurações) e rode `uv run python -m radar matriculas` antes do passo c.

- [x] **0) Atualizar o banco (obrigatório; já feito pelo Claude em 13/12/2026).** O banco ganhou a tabela das análises. Sem a migração, tudo que avalia os imóveis falha com erro de banco: o `radar api` (lista e detalhe da página do Radar), as visitas da extensão (`POST /visitas`), o `radar funil`, o e-mail das 07:00 e o servidor MCP. Rode de novo só se aparecer um erro de tabela `analises`:
  ```powershell
  cd backend; uv run python -m alembic upgrade head
  ```
  - Esperado: termina sem erro (se já estava feito, não imprime nenhum "Running upgrade").
  - Depois feche a janela do `radar api` e abra de novo (`uv run python -m radar api`), gere o build da extensão (`cd ..\extension; npm run build`) e recarregue-a em `chrome://extensions`.
- [x] **a) Preparar o OCR (escolha um dos dois).** *(Feito em 13/12/2026: container `radar-ocr` no `.env`.)*
  - **Opção 1, Tesseract no Windows:**
    ```powershell
    winget install UB-Mannheim.TesseractOCR
    ```
    Na instalação, marque o idioma **Portuguese** (em "Additional language data"). Depois, numa janela nova do PowerShell:
    ```powershell
    tesseract --list-langs
    ```
    - Esperado: a lista tem `por`.
    - Se o Windows bloquear o `tesseract.exe` ou o comando não for achado: use a opção 2.
  - **Opção 2, Tesseract no Docker** (o Docker já está instalado). Na raiz da worktree:
    ```powershell
    docker build -t radar-ocr docker/ocr
    ```
    Depois, no `.env`, troque a linha do OCR por:
    ```
    RADAR_OCR_COMANDO=docker run --rm -i radar-ocr tesseract
    ```
    - Esperado: o build termina sem erro (se a imagem já existe, ele termina rápido).
- [x] **b) Instalar o Ollama e baixar o modelo.** *(Feito: qwen3:8b.)*
  ```powershell
  winget install Ollama.Ollama
  ```
  Feche e abra o PowerShell (para ele achar o comando novo) e baixe o modelo:
  ```powershell
  ollama pull qwen3:8b
  ```
  - Esperado: o download do modelo (uns 5 GB) termina com "success".
  - Para usar outro modelo, troque `RADAR_MODELO_IA` no `.env` (por exemplo `RADAR_MODELO_IA=ollama:outro-modelo`) e rode `ollama pull` dele.
  - Se o `ia analisar` disser "Ollama fora do ar": abra o Ollama pelo menu Iniciar ou rode `ollama serve` numa janela separada.
- [x] **c) Ler uma matrícula e conferir no PDF.** *(13/12/2026: leitura feita, levou 55 min e teve confiança 0,00; o qwen3:8b citou trechos que não existem e não informou o ato dos ônus, e a conferência marcou tudo como não verificado. Falta conferir no PDF e decidir o modelo forte, item a do plano 10.)*
  ```powershell
  cd backend; uv run python -m radar ia analisar --limite 1
  ```
  - Esperado: uma linha com o número do imóvel e "lida em N s" (pode levar alguns minutos), e no fim "IA: 1 analisada, 0 com erro; ...". O `--limite` conta documentos: a matrícula e o edital de um imóvel são dois.
  - Se der erro: a linha mostra o motivo (OCR não achado, Ollama fora do ar). Corrija e rode de novo; o OCR já feito não é refeito.

  Depois, com o número que apareceu:
  ```powershell
  uv run python -m radar ia ver NUMERO_DO_IMOVEL
  ```
  Abra o PDF da matrícula (fica na raiz da worktree, em `dados\caixa\matriculas\NUMERO_DO_IMOVEL.pdf`) e compare: os ônus, se foram cancelados e a data da certidão. Anote cada erro do modelo (ônus que faltou, ônus inventado, cancelamento errado, data errada). Essas anotações viram a base da avaliação do plano 10.
- [ ] **d) Antes de ligar `RADAR_IA_PERMITE_EXTERNO=true`, conferir o mascaramento.** Faça isso com uma matrícula sua de verdade: depois de uma análise local, rode `uv run python -m radar ia ver NUMERO_DO_IMOVEL`, e/ou peça ao Claude para rodar o `anonimizar` no texto guardado e mostrar só o resultado mascarado.
  - Nomes sem palavra-marca antes (proprietário, adquirente etc.) não são mascarados. Se achar um nome solto, não ligue o modo externo.

## Plano 10 (IA com escalada)

O Radar agora dá uma nota de confiança (0 a 1) a cada leitura de matrícula. Quem dá a nota é o código, não o modelo. Se a nota ficar abaixo de 0,7, ele pode chamar um modelo mais forte uma única vez. Sem modelo forte, nada muda: a leitura local fica, com a nota anotada, e a página mostra "confiança baixa: confira no PDF". Só você pode fazer estes passos:

- [ ] **a) Decidir se quer um modelo forte.** Ele é opcional. Duas opções:
  - **Um modelo maior no Ollama local** (o texto não sai da máquina). Baixe e escreva no `.env`:
    ```powershell
    ollama pull qwen3:32b
    ```
    ```
    RADAR_MODELO_IA_FORTE=ollama:qwen3:32b
    ```
    - Esse modelo é bem mais lento e pede mais memória. Troque por outro que o seu PC aguente.
  - **Um modelo de API, como o da Anthropic** (o texto sai da máquina, anonimizado). Só faça depois do passo "d" do plano 9 (conferir o mascaramento com uma matrícula sua). No `.env`:
    ```
    RADAR_MODELO_IA_FORTE=anthropic:claude-haiku-5-5
    ANTHROPIC_API_KEY=sua-chave-aqui
    RADAR_IA_PERMITE_EXTERNO=true
    ```
    - A chave fica só no `.env` (o git ignora). Nunca cole a chave no chat nem no código.
    - Se deixar `RADAR_IA_PERMITE_EXTERNO=false`, o forte externo não é usado e o `ia analisar` avisa: "modelo forte externo desligado: RADAR_IA_PERMITE_EXTERNO=false". Sem a `ANTHROPIC_API_KEY`, também não, com o aviso "modelo forte desligado: falta ANTHROPIC_API_KEY".
  - O forte também é chamado quando o modelo local falha (por exemplo, Ollama desligado).
- [ ] **b) Rodar a leitura.**
  ```powershell
  cd backend; uv run python -m radar ia analisar --limite 3
  ```
  - Esperado: cada linha traz "confiança 0,NN". Se o forte foi chamado, aparece "(escalou para o modelo forte)".
  - Com forte ligado, as matrículas já lidas antes (sem nota) ou com nota baixa voltam para a fila uma vez. Isso gasta tempo, e dinheiro no caso da API.
  - Se o forte falhar (sem crédito, fora do ar), fica a leitura local com o motivo "modelo forte falhou: ..." e a matrícula volta à fila até o forte falhar 2 vezes nela.
  - Atenção: a releitura grava uma análise nova, e o `ia ver` e a página mostram só a última. Às vezes a nova é pior que uma anterior (a escolha da melhor só vale entre o local e o forte da mesma rodada). Se estranhar uma matrícula, confira no PDF.
  - `uv run python -m radar ia ver NUMERO_DO_IMOVEL` mostra a nota e os motivos dela.
- [ ] **c) Atualizar o banco (o Claude faz na hora de juntar o trabalho).** A migração `0010` acrescenta a nota na tabela das análises:
  ```powershell
  cd backend; uv run python -m alembic upgrade head
  ```
- [ ] **d) (Opcional) Mudar o limiar.** `RADAR_IA_CONFIANCA_MINIMA` no `.env` (padrão 0,7). Mais alto escala mais; mais baixo escala menos.
- [ ] **e) Avaliar os modelos com matrículas suas (opcional, mas é assim que se escolhe o limiar e o modelo).**
  1. Escolha de 5 a 10 matrículas já baixadas e copie os PDFs para `dados/avaliacao/matriculas/` (a pasta `dados/` o git ignora).
  2. Crie `dados/avaliacao/rotulos.json`. Abra cada PDF, leia, e anote o que há de verdade. Exemplo com dados inventados:
     ```json
     [
       {
         "arquivo": "matriculas/exemplo-1.pdf",
         "onus": [
           {"tipo": "penhora", "cancelado": false},
           {"tipo": "alienacao_fiduciaria", "cancelado": true}
         ],
         "fracao_ideal": false,
         "data_certidao": "2026-08-28"
       }
     ]
     ```
     - Tipos de ônus: `penhora`, `indisponibilidade`, `arrolamento`, `acao_judicial`, `hipoteca`, `usufruto`, `alienacao_fiduciaria`, `outro`. `cancelado` é `true` se o ônus já foi cancelado na própria matrícula.
     - Se não souber `fracao_ideal` ou `data_certidao`, escreva `null`: aquele campo não conta na nota daquele documento.
  3. Rode com o modelo local:
     ```powershell
     cd backend; uv run python -m radar ia avaliar --modelos "ollama:qwen3:8b"
     ```
     - Esperado: uma tabela (acerto, tempo, custo) e um arquivo em `dados/avaliacao/relatorios/`. Demora (o modelo local é lento).
     - A coluna "Escaladas" fica sempre em 0 aqui: na avaliação, cada modelo lê sozinho, sem o fluxo de escalada.
     - Preço em `backend/precos_modelos.toml` só é pedido para modelo de API (o Ollama não cobra).
  4. Para comparar com um modelo de API (opcional): ligue `RADAR_IA_PERMITE_EXTERNO=true` e ponha `ANTHROPIC_API_KEY` no `.env`; confira os preços do dia na página do provedor e ajuste `backend/precos_modelos.toml`; rode com os dois modelos:
     ```powershell
     uv run python -m radar ia avaliar --modelos "ollama:qwen3:8b,anthropic:claude-haiku-5-5"
     ```
     - Com modelo de API, todos os modelos leem o texto anonimizado, para a comparação ser justa. Um documento que ainda tenha CPF ou CNPJ depois disso sai da avaliação, com aviso.
     - Para ver no LangSmith, ponha `LANGSMITH_API_KEY` no `.env` e acrescente `--langsmith`. Sobe só o texto anonimizado e o rótulo, mais as métricas. Sem a chave, aparece "LangSmith indisponível; resultados só locais" e o relatório sai igual.
     - **Antes de usar o `--langsmith`, faça o passo "d" do plano 9** (conferir o mascaramento numa matrícula sua). O dataset fica guardado num serviço de terceiros com o texto anonimizado das suas matrículas, e um nome sem palavra-marca antes (proprietário, adquirente etc.) pode passar sem máscara. Se achou um nome solto no passo "d", não use o `--langsmith`.
  5. Com a tabela na mão, escolham juntos `RADAR_IA_CONFIANCA_MINIMA` e o modelo padrão, e anotem a escolha no README.
- [ ] **f) Tirar o print da página do Radar para o README.** O repositório é público, então a imagem não pode mostrar dado que identifique alguém nem número de imóvel real. Abra a página do Radar, deixe só o que não identifica (por exemplo, a tela de configurações, ou a lista com os números e endereços cobertos ou borrados num editor de imagem). Salve como `docs/imagens/radar.png` e peça ao Claude para ligar a imagem na seção 2 do `README.md` (hoje o texto diz que ela ainda não está lá).

## Planos anteriores (ainda abertas)

- [x] Aprovar o servidor MCP numa sessão nova aberta na pasta da worktree (plano 4). *(Feito em 13/12/2026.)*
- [ ] Agendador diário (plano 2): só depois do merge no checkout principal.
