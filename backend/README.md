# Backend do radar-leiloes

Coleta a lista de imóveis da Caixa (RS), guarda cada versão num Postgres local com o histórico de cada imóvel e aplica o funil de regras (etapa 1). Os comandos rodam em `backend/`.

## Primeira vez

1. Na raiz do repositório: `Copy-Item .env.example .env`. Abra o `.env` e troque a senha nos três lugares (`RADAR_DB_SENHA` e as duas URLs). Use só letras e números: `@ : / %` quebram a URL.
2. Na raiz: `docker compose up -d` (sobe o Postgres).
3. Em `backend/`: `uv sync`
4. Em `backend/`: `uv run python -m alembic upgrade head` (cria as tabelas).

O driver do banco é o pg8000 (Python puro), porque o Windows Application Control deste PC bloqueia a DLL do psycopg.

## Comandos

Sempre `uv run python -m radar ...`:

- `coletar [--arquivo CAMINHO]`: baixa o CSV da Caixa (no máximo uma tentativa por hora) e grava a versão nova. Com `--arquivo`, importa um CSV já salvo, sem rede e sem contar no limite.
- `configurar [--arquivo CAMINHO]`: importa preferências e custos do TOML (padrão: `preferencias.toml`, que serve só para isso) e grava no banco. Na primeira vez, as regras ficam no perfil Conservador; depois, ficam como estão.
- `perfil NOME`: aplica `conservador`, `equilibrado` ou `agressivo` (regras ligadas e folga do caixa).
- `regra NOME --ligar` ou `--desligar`: muda uma regra; o nome do perfil fica e a tela mostra "(alterado)".
- `configuracao`: mostra preferências, custos, perfil e regras gravados.
- `funil [--arquivo CAMINHO] [--config CAMINHO]`: lista quem passa na etapa 1, com alertas e informativos. Sem `--arquivo`, lê imóveis e configuração do banco; `--config` troca só preferências e custos pelo TOML. Com `--arquivo`, não usa o banco (TOML e perfil Conservador).
- `coletas [--limite N]`: mostra as últimas tentativas e quantos downloads dos últimos 7 dias foram bloqueados.
- `historico NUMERO`: mostra o histórico de um imóvel (entrou, mudou, saiu, voltou).
- `matriculas [--limite N] [--dados-dir PASTA]`: baixa a matrícula (PDF) de quem passa na etapa 1 e ainda não a tem: até 20 por execução (ou `--limite`), com 5 s entre downloads. O `coletar` (sem `--arquivo`) já chama isso no fim. A Caixa respondendo 404 marca "matrícula indisponível"; erro de rede volta a ser tentado depois de 24 h e 404 depois de 7 dias; uma resposta 3xx (provável anti-robô) para a leva na hora. Os PDFs ficam em `dados/caixa/matriculas/NÚMERO.pdf` (o banco guarda o caminho relativo a `dados/`, que o git ignora). A matrícula da Caixa é imagem: quem lê é o `ia analisar` (OCR e IA, veja abaixo). Lembrete que a saída repete: tire uma matrícula atualizada no cartório antes de arrematar.
- `documentos NUMERO`: mostra a matrícula (status, arquivo, data da tentativa, o lembrete do cartório) e o edital (código, status, datas do 1º e do 2º leilão, site e leiloeiro, com "não encontrado no edital" no que o texto não trouxe). O edital só é baixado quando uma visita da extensão revela o código dele na página do imóvel: a API baixa em segundo plano, guarda o PDF em `dados/caixa/editais/CÓDIGO.pdf` e lê as datas (fuso de São Paulo). Retentativa do edital: erro volta a ser tentado depois de 24 h, 404 depois de 7 dias, e um código já baixado nunca é baixado de novo (nem para outro imóvel que cite o mesmo código); depois de um redirecionamento (3xx) num edital, nenhum edital é pedido por 24 h; um erro novo não apaga as datas do último edital baixado. Se as duas datas já passaram e o imóvel continua na lista em Leilão SFI ou Licitação Aberta (com o edital do código lido na última visita), a tabela do `funil` marca `encerrado?`.
- `token`: gera um token aleatório para a API local; ponha em `RADAR_API_TOKEN` no `.env` e cole nas opções da extensão.
- `api [--host ENDEREÇO]`: sobe a API local que a extensão consulta (`GET /saude`, `GET /fila`, `POST /visitas`), na porta `RADAR_API_PORTA` (padrão 8765) e só em `127.0.0.1`. Todo pedido, menos `/saude`, exige `Authorization: Bearer <token>`. Mantenha o terminal aberto enquanto a extensão trabalha.
- `visitas [--limite N]`: lista as últimas visitas da extensão. `visitas texto ID` imprime o texto bruto de uma visita e `visitas reprocessar` reaplica o parser atual aos textos guardados.
- `mcp`: sobe o servidor MCP, só de leitura, por stdio (veja a seção abaixo). Quem inicia é o assistente, não você.
- `ia analisar [--limite 5] [--dados-dir PASTA]` e `ia ver NUMERO`: leitura da matrícula e do edital por IA, com nota de confiança e escalada opcional para um modelo forte; `ia avaliar --modelos LISTA [--rotulos CAMINHO] [--langsmith]`: compara modelos em matrículas rotuladas à mão (veja "Leitura por IA" abaixo).

## Servidor MCP (só leitura)

O `radar mcp` deixa um assistente de IA (Claude Code ou Claude Desktop) consultar o banco do radar e responder perguntas como "o que caiu de preço esta semana?". Ele só lê: não coleta, não grava e a sessão do banco abre em modo só leitura. Toda resposta traz o aviso de que é estudo e triagem, não assessoria jurídica nem financeira.

As 5 ferramentas:

- `imoveis_que_cabem(cidade, limite)`: imóveis ativos que passam no funil e cabem no seu caixa, do menor ao maior caixa necessário.
- `quedas_de_preco(dias)`: imóveis cujo preço caiu nos últimos `dias` (1 a 90, padrão 7).
- `historico_de_preco(numero)`: histórico de um imóvel (entrou, mudou, saiu, voltou).
- `imoveis_que_sairam(dias)`: imóveis que saíram da lista nos últimos `dias`.
- `ultimas_coletas(limite)`: últimas tentativas de coleta e quantos downloads dos últimos 7 dias foram bloqueados.

A sessão só leitura protege contra escrita acidental, não contra código hostil rodando no mesmo processo.

Banco vazio ou sem configuração devolve lista vazia com uma `mensagem` dizendo o que falta (`radar coletar`, `radar configurar`). Banco fora do ar devolve erro da ferramenta pedindo `docker compose up -d`.

### Claude Code

O arquivo `.mcp.json`, na raiz do repositório, já registra o servidor. Abra o Claude Code neste repositório: na primeira vez ele pede a sua aprovação do servidor `radar-leiloes`. O servidor lê o `.env` sozinho; o `.mcp.json` não tem segredo.

### Publicado, com o PC desligado

`radar.mcp.hospedado` é o mesmo servidor para o [FastMCP Gateway](https://docs.horizon.prefect.io/overview.md), que faz o login e só deixa entrar quem é da sua organização.

1. `uv run python -m radar leitor` cria no banco o usuário `radar_leitor`, que só lê, e guarda a URL dele em `RADAR_MCP_DATABASE_URL`, no `.env`. Rodar de novo troca a senha.
2. Na hospedagem, crie um servidor a partir do repositório com entrypoint `backend/src/radar/mcp/hospedado.py:mcp` e **Authentication ligado**. Deixe Requirements vazio, para valerem as versões do `uv.lock`.
3. Cole aquela URL na variável `RADAR_DATABASE_URL`, sensível e só em Production.
4. Em Settings, General, Data Controls, desligue "Log MCP Requests" e "Log MCP Responses": sem isso, a hospedagem guarda as respostas, que mostram quanto sobra do seu caixa.

### Claude Desktop

Você mesmo edita o `claude_desktop_config.json` (menu Configurações, Desenvolvedor, Editar configuração) e troca o caminho de exemplo pelo caminho absoluto do `backend/` neste PC:

```json
{
  "mcpServers": {
    "radar-leiloes": {
      "command": "uv",
      "args": ["run", "--directory", "C:\\caminho\\para\\radar-leiloes\\backend", "python", "-m", "radar", "mcp"],
      "env": { "PYTHONUTF8": "1" }
    }
  }
}
```

Reinicie o Claude Desktop depois de salvar.

## API no Docker (opcional)

No dia a dia, `uv run python -m radar api` basta. Se preferir a API em container, na raiz do repositório:

```powershell
docker compose --profile api up -d --build
curl http://127.0.0.1:8765/saude
```

A API grava os editais na pasta de `RADAR_DADOS_DIR` (opcional no `.env`; padrão: `dados/` na raiz do repositório). No container, o `compose.yaml` já define `/dados`, a pasta `dados/` da raiz.

O container usa o `.env` (precisa de `RADAR_API_TOKEN`), fala com o banco pelo nome `banco` e publica a porta só em `127.0.0.1`. Para desligar só a API, sem derrubar o banco: `docker compose --profile api stop api` e `docker compose --profile api rm -f api`. Não use as duas formas ao mesmo tempo, porque as duas querem a porta 8765.

## Agendar a coleta

Para rodar 4 vezes por dia (00:00, 06:00, 12:00 e 18:00), na raiz do repositório:

```powershell
powershell -ExecutionPolicy Bypass -File backend\scripts\agendar-coleta.ps1
```

Para remover: `Unregister-ScheduledTask -TaskName 'radar-leiloes coletar'`

O que precisa estar ligado: o Docker Desktop (configure para iniciar com o Windows) e você logado, porque a tarefa só roda com o usuário logado. Se o PC estava desligado num horário, a tarefa roda quando ele ligar. Ela também roda com o notebook na bateria, e é encerrada se passar de 30 minutos.

O log fica em `dados/logs/coleta.log`.

## Leitura por IA (matrícula e edital)

Para quem passa na etapa 1 e já tem a matrícula baixada, o radar faz o OCR do PDF (Tesseract em português) e um modelo de linguagem lê o texto: ônus (penhora, indisponibilidade, arrolamento, ação judicial, hipoteca, usufruto, alienação fiduciária) e se foram cancelados, fração ideal e data da certidão. O edital vigente (o mesmo que dá as datas do leilão) também é lido, atrás de menção a ocupação do lote desse imóvel. Esses achados entram nas mesmas regras da etapa 2, com a fonte "matrícula, lida por IA" ou "edital, lido por IA", ao lado da fonte da página: quando discordam, vale o mais grave.

Cada ônus vem com o trecho copiado do texto, e o radar confere, sem IA, se o trecho existe no OCR (no texto anonimizado, quando foi um modelo externo que leu): trecho que não existe, trecho sem a palavra do tipo do ônus, ou cancelamento sem trecho que fale em cancelamento e cite o ato do ônus (R-4, AV-7...) vira "não verificado", nunca red flag nem "passou". A ocupação lida no edital também precisa de trecho que diga o mesmo ("ocupado", ou "desocupado", "vago", "livre"). A data da certidão só aparece quando está escrita no texto lido. A alienação fiduciária é comum em imóvel retomado pela Caixa: aparece como informativo, não como red flag. A fração ideal também precisa de trecho que confere. Um edital pode ter vários lotes: a ocupação só conta se o número do imóvel aparece a até 2000 caracteres do trecho citado; senão fica "não verificado" ("não deu para ligar o trecho a este imóvel"). Quando sai uma matrícula nova (download novo), a leitura da antiga deixa de valer.

**A leitura por IA é triagem e pode errar: confira sempre no PDF da matrícula.** É estudo e triagem, não assessoria jurídica nem financeira.

Precisa de:

- **Tesseract** com o idioma português: `winget install UB-Mannheim.TesseractOCR` (marque o português na instalação). Se o Windows bloquear o `tesseract.exe`, use o container: `docker build -t radar-ocr docker/ocr` (na raiz) e `RADAR_OCR_COMANDO=docker run --rm -i radar-ocr tesseract` no `.env`.
- **Ollama**: `winget install Ollama.Ollama` e `ollama pull qwen3:8b`. O modelo local é lento (minutos por documento, só com CPU). O radar chama o Ollama com o raciocínio desligado (`reasoning=False`): ler a matrícula é extrair, e o "pensar" do qwen3 custava dezenas de minutos por documento.

Variáveis do `.env` (modelo em `.env.example`):

- `RADAR_OCR_COMANDO`: o comando do Tesseract (padrão `tesseract`).
- `RADAR_MODELO_IA`: `provedor:modelo` (padrão `ollama:qwen3:8b`).
- `RADAR_OLLAMA_URL`: endereço do Ollama (padrão `http://127.0.0.1:11434`).
- `RADAR_OLLAMA_NUM_CTX`: janela de contexto do Ollama em tokens (padrão 16384; o padrão do próprio Ollama, 2048, cortaria a matrícula em silêncio).
- `RADAR_IA_PERMITE_EXTERNO`: `false` (padrão). Privacidade: só o Ollama desta máquina recebe o texto completo. Um modelo de outro provedor, ou um Ollama em outra máquina, só é aceito com isto ligado, e aí o texto sai anonimizado: CPF, CNPJ, RG e os nomes que vêm logo depois de marcadores conhecidos (proprietário, adquirente, outorgante, devedor fiduciante, credor, exequente, executado, herdeiro, cônjuge, "casado com", "em favor de" e outros, no singular ou no plural) viram rótulos (`[CPF]`, `[NOME]`...). Um nome solto, sem marcador antes, não é trocado: a anonimização reduz o risco, não o elimina. Com `false`, essa configuração é recusada antes de ler qualquer documento.
- `ANTHROPIC_API_KEY` e `OPENAI_API_KEY`: as chaves dos modelos externos (só valem com `RADAR_IA_PERMITE_EXTERNO=true`). Cada modelo recebe só a chave do seu provedor (`anthropic:...` ou `openai:...`); o Ollama não recebe nenhuma. O radar nunca as mostra em saída nem em log.
- `RADAR_IA_TIMEOUT_S`: quanto esperar a resposta do modelo, em segundos (padrão 600). Passou disso, a análise fica registrada com o erro "o modelo não respondeu em N s" e o documento volta na próxima execução.
- `RADAR_MODELO_IA_FORTE`: modelo mais forte, opcional (vazio = sem escalada). Ex.: `ollama:qwen3:32b` (local), `openai:gpt-5.4-mini` ou `anthropic:claude-haiku-5-5` (externos: só com `RADAR_IA_PERMITE_EXTERNO=true` e a chave do provedor, e o texto vai anonimizado). Forte externo sem a licença, ou sem a chave, não é usado e o `ia analisar` avisa uma vez ("modelo forte desligado: falta ANTHROPIC_API_KEY").
- `RADAR_IA_CONFIANCA_MINIMA`: a nota mínima da leitura local (padrão 0,7); abaixo dela, o forte é chamado.
- `LANGSMITH_API_KEY`: só para `ia avaliar --langsmith` (envia o dataset anonimizado e as métricas). Vazia, a avaliação roda só local.
- `LANGSMITH_TRACING` (ou `LANGCHAIN_TRACING_V2`) ligado faz o `ia analisar` e o `ia avaliar` pararem com erro: o tracing mandaria o texto completo da matrícula para fora da máquina. Os dois sempre recusam o tracing, mesmo com `--langsmith`.

Comandos (em `backend/`):

```powershell
uv run python -m radar ia analisar --limite 1   # até N documentos (padrão 5; matrícula e edital contam um cada)
uv run python -m radar ia ver NUMERO            # ônus, cancelamentos, fração ideal, data da certidão, modelo, nota e motivos
uv run python -m radar ia avaliar --modelos "ollama:qwen3:8b"   # compara modelos em dados/avaliacao/rotulos.json
```

**Nota de confiança e modelo forte.** Cada leitura de matrícula ganha uma nota de 0 a 1, calculada pelo código (nunca pelo modelo): perde pontos por ônus que não confere com o texto, fração ideal sem trecho que confira, OCR ruim e data da certidão duvidosa. O andamento do `ia analisar` mostra "confiança 0,NN", e o `ia ver` mostra a nota e os motivos. Com `RADAR_MODELO_IA_FORTE`, o forte é chamado uma única vez por matrícula quando a nota fica abaixo de `RADAR_IA_CONFIANCA_MINIMA` ou quando o modelo local falha (Ollama fora do ar, por exemplo); fica a análise de nota maior (no empate, a local). Ligar o forte põe de volta na fila as matrículas já lidas sem nota ou com nota baixa, uma vez: isso gasta tempo e, com modelo de API, dinheiro. Depois de escalar, a matrícula não volta mais. Se o forte falhar (sem crédito, fora do ar), fica a leitura local com o motivo "modelo forte falhou: ..." e a matrícula volta à fila até o forte falhar 2 vezes nela; depois disso, não volta.

**Avaliação (`ia avaliar`).** Lê as matrículas rotuladas à mão em `dados/avaliacao/rotulos.json` (fora do git; o passo a passo está em [`docs/avaliacao-ia.md`](../docs/avaliacao-ia.md)) com cada modelo da lista e mostra precisão e revocação dos ônus, acerto da fração ideal e da data da certidão, tempo médio e custo. Cada modelo roda sozinho, sem escalada, então a coluna "Escaladas" fica em 0. O custo de um modelo que não é `ollama:` sai de `backend/precos_modelos.toml` (dólares por milhão de tokens, conferidos na página do provedor); sem o preço dele, o comando para antes de começar. O relatório vai para `dados/avaliacao/relatorios/AAAAMMDD-HHMMSS.csv`. Com um modelo externo na lista, ou com `--langsmith`, todos os modelos leem o mesmo texto anonimizado, e um documento em que ainda caiba um CPF ou CNPJ sai da avaliação com aviso.

O texto do OCR fica guardado (não é refeito). Um erro do OCR ou do modelo (por exemplo "Ollama fora do ar: rode `ollama serve`") fica registrado e o documento volta na próxima execução (os "pendentes" do resumo já o contam); os outros imóveis da leva seguem. Texto com menos de 500 caracteres (página em branco, PDF ruim) é registrado como "OCR sem texto suficiente", sem chamar o modelo, e sai da fila. O edital usa a camada de texto do PDF; com menos de 500 caracteres (edital escaneado), passa pelo OCR. Do edital, o modelo lê só os trechos em volta do número do imóvel (3000 caracteres antes e depois de cada vez que ele aparece); edital em que o número não aparece fica registrado como "número do imóvel não aparece no edital" e sai da fila. A conferência dos trechos citados usa sempre o texto inteiro. A página do Radar mostra, no detalhe, cada achado com a sua fonte, a data da certidão e o modelo que leu. Na ocupação, a sua anotação decide contra a leitura por IA, e a pendência "ocupação: confira" só sai com a sua anotação "desocupado".

## E-mail diário

O radar manda por e-mail o que mudou desde o último envio diário que deu certo no mesmo canal (sem nenhum, as últimas 24 horas): imóveis novos que cabem no caixa, quedas de preço, red flags novas, imóveis que saíram da lista e os acompanhados em destaque, cada um com o link da página da Caixa. Todo e-mail termina com a saúde da coleta e o aviso de que é estudo e triagem, não assessoria jurídica nem financeira.

Variáveis do `.env` (modelo em `.env.example`):

- `RADAR_NOTIFICADOR`: `arquivo` (padrão) grava o e-mail como `.eml` em `dados/emails/` e não manda nada (abre no Outlook ou no navegador); `smtp` manda de verdade.
- `RADAR_SMTP_HOST`, `RADAR_SMTP_PORTA` (587 usa STARTTLS; 465 usa SSL direto), `RADAR_SMTP_USUARIO`, `RADAR_SMTP_SENHA`, `RADAR_EMAIL_REMETENTE` e `RADAR_EMAIL_DESTINATARIO`.
- `RADAR_LINK_RADAR`: o link "Abrir o Radar" (padrão `http://radar.localhost/`; vazio = sem link).

No Gmail e no Outlook, a senha do SMTP é uma "senha de app", criada na sua conta (exige verificação em duas etapas); nunca use a senha normal. A senha nunca aparece em saída de comando, log nem registro de envio.

Comandos (em `backend/`):

```powershell
uv run python -m radar email diario   # resumo desde o último envio; código 1 se falhar
uv run python -m radar email teste    # mensagem fixa "Radar: teste de envio", para conferir o SMTP
uv run python -m radar envios         # lista os envios, com canal, ok ou erro
```

`email diario` e `email teste` aceitam `--dados-dir PASTA` (padrão: `RADAR_DADOS_DIR`, senão `dados/`); com `RADAR_NOTIFICADOR=arquivo`, o `.eml` vai para `PASTA/emails/` e o comando imprime o caminho completo. O resultado da última verificação (a última rodada do play) não tem comando: vai pelo botão "enviar por e-mail" da página do Radar, que chama `POST /email/verificacao`.

Um envio que falhou fica registrado e não avança o marco: o próximo resumo cobre o mesmo período. Cada canal (`arquivo` e `smtp`) tem o próprio marco: os `.eml` gravados enquanto o SMTP não está configurado não contam para o primeiro e-mail de verdade, que cobre as últimas 24 horas.

### Agendar o envio

Para mandar todo dia às 07:00, na raiz do repositório:

```powershell
powershell -ExecutionPolicy Bypass -File backend\scripts\agendar-email.ps1
```

Use `-Horario` para outro horário. Para remover, use `Unregister-ScheduledTask` com o nome da tarefa que o script imprime.

## Rodada na nuvem e backup

O `.github/workflows/ciclo.yml` roda o `radar ciclo` às 7h23, 11h23 e 15h23 (São Paulo), sem acessar a Caixa. Ele só roda na `main` e com a variável `RADAR_NUVEM_LIGADA=true` no repositório. Os segredos ficam no ambiente `nuvem`: `RADAR_DATABASE_URL`, `RADAR_SMTP_HOST`, `RADAR_SMTP_USUARIO`, `RADAR_SMTP_SENHA`, `RADAR_EMAIL_REMETENTE` e `RADAR_EMAIL_DESTINATARIO`; a porta, se não for 587, vai na variável `RADAR_SMTP_PORTA`.

- **Migração:** a nuvem nunca migra o banco. Depois de um merge com migração nova, rode `uv run python -m alembic upgrade head` no PC; até lá, a rodada falha de propósito.
- **No PC:** `scripts/agendar_ciclo.ps1 -Nuvem` troca a tarefa do Windows por `radar apoio` e `radar backup`.
- **Backup:** `radar backup` grava `dados/backups/radar-AAAA-MM-DD.sql.gz` uma vez por semana (`--agora` força) e guarda os 8 mais novos. Os mapas ficam de fora: refaça com `radar mapas`. Para voltar um backup, use um banco **vazio**:

```bash
gunzip -c dados/backups/radar-AAAA-MM-DD.sql.gz | docker compose exec -T banco psql -v ON_ERROR_STOP=1 -U radar -d BANCO_VAZIO
```
