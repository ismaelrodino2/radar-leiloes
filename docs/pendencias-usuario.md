# Pendências que só você pode fazer

Feitas à noite, sem você. Cada item tem o comando exato. Rode os comandos no PowerShell, na pasta da worktree:

```powershell
cd C:\Users\User\radar-leiloes\.claude\worktrees\feat-plan-2-database-history-a3514a
```

## Plano 5 (API e extensão)

- [ ] **Recarregar a extensão no Chrome** (mudou nesta noite). Primeiro gere o build:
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
- [ ] **Conferir um PDF de matrícula real:** com o seu caixa de R$ 20.000, nenhum imóvel passa na etapa 1, então nenhuma matrícula foi baixada. Quando algum passar, rode `uv run python -m radar matriculas` e abra um PDF em `dados\caixa\matriculas\`.
- [ ] **Decidir sobre números reais no repositório:** o documento `docs/produto/recon-caixa-2026-12-12.md` (já enviado ao GitHub) cita dois números reais de imóvel. Se quiser apagar, é preciso editar esse arquivo e, para sumir do histórico, reescrever commits. Eu não mexi.

## Plano 7 (página do Radar)

- [ ] **Usar a página do Radar no Chrome.** Antes: reinicie o `radar api` (item do plano 6) e gere o build da extensão (`cd extension; npm run build`). Recarregue a extensão em `chrome://extensions` e clique em "abrir o Radar" no popup. Roteiro:
  1. A lista mostra os mesmos imóveis do `radar funil`.
  2. Abra o detalhe de um imóvel: confira o caixa decomposto e as pendências. Se tiver matrícula baixada, clique para abrir o PDF.
  3. Anote "desocupado" com a data de hoje: a pendência de ocupação some.
  4. Ponha um valor de mercado 10% acima da avaliação: o "desconto real" aparece ao lado do desconto da Caixa. Digite só o número, do jeito brasileiro, sem "R$": `250.000` ou `250.000,00` (vírgula nos centavos). Ao lado do campo aparece "R$ 250.000,00" para você conferir; `2.5` ou `250.000.00` dão erro.
  5. Em Configurações, ponha caixa `30.000` (ou `30.000,00`) **sem salvar**: ao lado aparece "R$ 30.000,00", o contador muda, a lista não.
  - Eu já conferi a API com os seus dados reais (lista, detalhe, simulação e token). Falta ver a tela.

## Plano 8 (e-mail)

Eu não pude testar estas três coisas à noite (não tenho navegador de verdade, e-mail de verdade nem o Agendador). Faça na ordem.

- [ ] **a) Testar o link `radar.localhost`.**
  1. Gere o build e recarregue a extensão:
     ```powershell
     cd extension; npm run build; cd ..
     ```
     Depois abra `chrome://extensions`, ache "Radar" e clique na setinha redonda de recarregar.
  2. Numa aba nova do Chrome, digite `http://radar.localhost/` e dê Enter.
  - Esperado: abre a página do Radar (a lista de imóveis).
  3. O teste que vale é o clique no e-mail, porque o link de verdade sai do Gmail. Depois do passo b (SMTP configurado), mande um resumo: `cd backend; uv run python -m radar email diario`. Abra esse e-mail no Chrome (Gmail na web) e clique em "Abrir o Radar". (O `email teste` do passo b não tem esse link.)
  - Esperado: abre a página do Radar numa aba do Chrome.
  - Se não abrir: me avise que falhou, que eu faço a troca. A troca é tirar a regra (`extension/public/regras.json`) e a permissão do manifesto, e deixar `RADAR_LINK_RADAR=` vazio no `.env`. Daí o e-mail só diz "clique no ícone do Radar no Chrome".
- [ ] **b) Configurar o e-mail de verdade (SMTP) e mandar um teste.**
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
- [ ] **c) Agendar o envio das 07:00.** Na raiz da worktree:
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

## Planos anteriores (ainda abertas)

- [ ] Aprovar o servidor MCP numa sessão nova aberta na pasta da worktree (plano 4).
- [ ] Agendador diário (plano 2): só depois do merge no checkout principal.
