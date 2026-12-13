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

## Planos anteriores (ainda abertas)

- [ ] Aprovar o servidor MCP numa sessão nova aberta na pasta da worktree (plano 4).
- [ ] Agendador diário (plano 2): só depois do merge no checkout principal.
