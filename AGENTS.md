## radar-leiloes

Radar que coleta imóveis de leilão e de venda direta, começando pelo CSV da Caixa no RS. Ele filtra tudo com regras determinísticas e só depois usa IA nos poucos imóveis que sobram. É um monorepo com `backend/` em Python (FastAPI, Postgres) e `extension/` (extensão do Chrome em TypeScript e React, que traz também a página do Radar). O `README.md` da raiz conta o problema, a arquitetura e as decisões. As decisões de produto, as regras de negócio e a stack estão em `docs/contexto-projeto.md`. O trabalho é organizado com o plugin Superpowers: specs em `docs/superpowers/specs/` e planos em `docs/superpowers/plans/`.

## Política

- O repositório é público. Nunca versione material do curso (transcrições, apostilas) nem trechos copiados dele: o material fica em `conhecimento-privado/`, que o git ignora, e as regras entram no repositório escritas com palavras próprias.
- Nunca implemente nem execute lance, habilitação, pagamento, aceite de termos ou login em nome do usuário. O produto só coleta, pesquisa e analisa.
- Nunca invente dado de imóvel. Tudo que é exibido vem da fonte.
- Toda análise mostrada ao usuário avisa que é estudo e triagem, não assessoria jurídica nem financeira.
- Nunca coloque chave de API ou senha no código: use `.env`, que o git ignora, e documente a variável em `.env.example`.
- Guarde os dados coletados (CSV, HTML, PDFs de matrícula e edital) em `dados/`, que o git ignora. Nunca force a adição desses arquivos.

## Onde estão as coisas

- Antes de propor stack, fonte de dados ou regra de negócio, leia `docs/contexto-projeto.md`.
- Specs (saída do brainstorming) ficam em `docs/superpowers/specs/` e planos de implementação em `docs/superpowers/plans/`.

## Rodando e verificando

- Backend (rodar em `backend/`, sempre com `python -m`, porque o Windows deste PC bloqueia os `.exe`): `uv sync`, `uv run python -m pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run python -m mypy src tests`, `uv run python -m alembic upgrade head` e `uv run python -m radar ...` com `coletar [--arquivo CAMINHO]` (baixa o CSV da Caixa e grava a versão no banco), `funil [--arquivo CAMINHO]` (lista quem passa na etapa 1; sem `--arquivo`, lê imóveis e configuração do banco), `configurar [--arquivo CAMINHO]` (importa preferências e custos de `preferencias.toml`, o padrão; o TOML só serve para isso), `perfil NOME`, `regra NOME --ligar|--desligar`, `configuracao`, `coletas`, `historico NUMERO`, `matriculas [--limite N]` (baixa a matrícula em PDF de quem passa na etapa 1; o `coletar` já chama), `documentos NUMERO` (matrícula e edital baixados, datas do leilão), `email diario` (manda o resumo desde o último envio que deu certo no mesmo canal; sai com código 1 se falhar), `email teste` (manda a mensagem fixa "Radar: teste de envio", para conferir o SMTP; os dois aceitam `--dados-dir`, padrão `RADAR_DADOS_DIR` ou `dados/`, e com `RADAR_NOTIFICADOR=arquivo` dizem onde gravaram o `.eml`), `envios` (lista os envios de e-mail, com o canal; o resultado da última verificação vai por e-mail pelo botão "enviar por e-mail" da página do Radar, que chama `POST /email/verificacao`), `ia analisar [--limite 5]` (OCR da matrícula e leitura da matrícula e do edital por IA, só de quem passa na etapa 1; recusa com `LANGSMITH_TRACING` ligado), `ia ver NUMERO` (ônus, cancelamentos, fração ideal, data da certidão, nota de confiança e modelo, com os trechos citados), `ia avaliar --modelos "a,b" [--rotulos CAMINHO] [--langsmith]` (compara modelos em matrículas rotuladas à mão: acerto, tempo e custo; grava o relatório em `dados/avaliacao/relatorios/`) `mcp` (servidor MCP por stdio, só leitura; o `.mcp.json` da raiz o registra no Claude Code), `mapas baixar [--dados-dir]` (baixa uns 1 GB de mapas públicos para `dados/mapas/`: CNEFE, renda e setores do Censo 2022, favelas do IBGE, mancha da enchente de 2024 da UFRGS e o extrato Sul do OpenStreetMap; o que já está baixado fica, e o OSM renova a cada 30 dias), `mapas carregar [--so FONTE]` (converte os mapas no container do GDAL e grava no schema `mapas` do PostGIS), `mapas calibrar [--arquivo CAMINHO]` (nota de localização dos lugares de referência de `dados/localizacao/referencias.toml`, com a conferência "todo bom acima de todo ruim"; o formato está em `backend/referencias.exemplo.toml`) e `localizar [--todos]` (mede nos mapas os imóveis da lista; o `coletar` já chama, também com `--arquivo`).
- Os testes de banco precisam de `docker compose up -d` (na raiz) e de `RADAR_DATABASE_URL_TESTE` no `.env`; sem ela, são pulados. O banco precisa da imagem PostGIS (`postgis/postgis:18-3.6`, a do `compose.yaml` e do CI): sem ela, a migração 0011 para com a instrução de troca.
- `pre-commit`: ruff (`--fix`) e `ruff format` nos arquivos de `backend/` a cada commit. Instale uma vez, na raiz: `uv run --project backend python -m pre_commit install` (neste PC o `pre-commit.exe` é bloqueado, então use `python -m pre_commit`).
- CI: `.github/workflows/backend.yml` roda ruff, format, mypy e pytest (com Postgres de serviço) a cada push e pull request.
- Extensão do Chrome (rodar em `extension/`; precisa do Node.js): `npm ci`, `npm test`, `npm run typecheck`, `npm run lint`, `npm run test:e2e` (compila e abre a extensão de verdade no Edge, via Playwright, sem visitar a Caixa nem falar com o `radar api`; outro navegador com `RADAR_E2E_NAVEGADOR`) e `npm run build` (gera `dist/`, que se carrega no Chrome em modo desenvolvedor; veja `extension/README.md`). A API que ela consulta sobe com `uv run python -m radar api` (ou `docker compose --profile api up -d --build`). Os mesmos comandos cobrem a página do Radar (`radar.html`, em `extension/src/radar/`).
- Não há frontend separado (Next.js): a interface é a extensão do Chrome com a página do Radar.
- Os rótulos da avaliação de IA ficam em `dados/avaliacao/rotulos.json` (e os PDFs em `dados/avaliacao/matriculas/`), fora do git; formato e passo a passo em `docs/avaliacao-ia.md`. Os preços por modelo ficam em `backend/precos_modelos.toml`.
- Tracing: `LANGSMITH_TRACING` ligado é recusado (`ia analisar` e `ia avaliar`). O único uso do LangSmith é o envio do dataset anonimizado e das métricas por `ia avaliar --langsmith` (com `LANGSMITH_API_KEY`); sem a chave, a avaliação roda só local.

## Convenções que diferem do padrão

- Nomes de branch e mensagens de commit em inglês. Código, docs e nomes do domínio seguem em português.
- Desenvolvimento com TDD: primeiro o teste, visto falhando, depois o código mínimo que o faz passar. Vale para backend e frontend.
- `core` (domínio e regras) não importa framework, banco, HTTP nem IA. O I/O fica em `adapters` e o HTTP em `api`.
- O funil é código determinístico. A IA roda só sobre imóveis que passaram no funil, nunca sobre a lista inteira.
- LangChain só na camada de modelo, atrás da interface `DocumentAnalyzer`. Nenhum outro módulo importa LangChain.
- Coleta com `httpx` mais um parser de HTML, sempre com rate limit e User-Agent identificável. Playwright só quando o site exigir.
- O MCP só lê: `radar.mcp` não grava, não coleta e não importa `cli`, `servicos.coleta` nem `download_caixa`; a sessão do banco dele é só leitura. Nada no `stdout` além do protocolo.
- A página do Radar usa shadcn/ui no tema neutro. Vermelho só para risco (red flag, alertas, "cabe só pela folga"); a única exceção são os erros de validação dos formulários.
- A página não calcula regra de negócio: mostra o que a API devolve. Dinheiro chega como texto e é só formatado.
- A notificação fica atrás da interface `Notificador` (`core/notificacao.py`), trocável: `NotificadorSmtp` e `NotificadorArquivo` (grava `.eml` em `dados/emails/`, o padrão). Ninguém fora de `servicos/email.py` escolhe o notificador. WhatsApp só pela API oficial da Meta, nunca Telegram.

## Armadilhas conhecidas

- A nota de localização (spec `2026-12-13-localizacao-design.md`) é só número: o `core` (`localizacao.py`, `geocodificacao.py`) recebe o que foi medido nos mapas e calcula faixas e nota; nada de IA. Sinal sem mapa carregado é "não verificado", nunca zero. Os mapas ficam no schema `mapas` (sem modelo SQLAlchemy; SQL em `adapters/mapas/`), e a conversão de gpkg, shp e pbf roda no container do GDAL (`RADAR_GDAL_COMANDO`), nunca num `.exe` do Windows. Testes usam o mapa inventado de `backend/tests/mapas_exemplo.py`.

- As regras de localização (plano 12) rodam na etapa 1: `lugar_evitado` (ligada em todos os perfis) lê a lista "nunca mais", que fica só no banco (`lugares_evitados`, migração 0012; rotas `GET`/`POST /lugares-evitados` e `DELETE /lugares-evitados/{id}`), nunca no TOML; `localizacao_fraca` (desligada em todos os perfis) só dá "achou" com nota completa e endereço achado pelo número ou pelo número vizinho. Nota parcial acima do limite só "passa" se, com o pior valor dos sinais que faltam, ela continuar acima (`AvaliacaoLocalizacao.pior_nota`); senão é "não verificado". O limite e os pontos da nota vêm da tabela opcional `[localizacao]` do `preferencias.toml` e de `localizacao` em `/configuracao` (sem o campo, vale o gravado).

- A tela da localização (plano 13) só mostra o que a API devolve: rótulos das faixas em `GET /configuracao` (`localizacao.faixas`, ignorado na volta), `localizacao_fraca` e `nota_provisoria` na lista. Enquanto `NOTA_CALIBRADA` (`core/localizacao.py`) for falso, toda nota sai com "Nota provisória, ainda não calibrada."; a calibração (spec 6.6) troca para verdadeiro, com teste. O `POST /lugares-evitados` devolve `novo`: a página só oferece "desfazer" quando é verdadeiro.

- O HTML de detalhe da Caixa vem em encoding latino. Decodifique explicitamente em vez de assumir UTF-8.
- A matrícula em PDF da Caixa é escaneada, só imagem. Extrair o texto direto devolve vazio, então use OCR (Tesseract em português).
- O CSV real da Caixa começa com uma linha em branco antes do título (o leitor já trata isso).
- Baixar o CSV duas vezes seguidas, em pouco tempo, devolveu um redirecionamento HTTP 302 (provável bloqueio anti-robô). Evite downloads repetidos e, ao testar, use `--arquivo` com o arquivo já salvo.
- O download da Caixa tem intervalo mínimo de 60 minutos entre tentativas, contando as que falharam. Para testar, use `coletar --arquivo`.
- As abas que a extensão abre ficam num grupo aberto: abas num grupo recolhido não carregam no Chrome, então nunca recolha o grupo "Radar".
- O Chrome encerra o service worker da extensão (MV3) depois de uns 30 s sem chamada de API, o mesmo tempo da espera por página. Durante a rodada, `comWorkerAcordado` o mantém acordado; ao subir, o worker fecha as abas da Caixa esquecidas no grupo "Radar".
- O `zoneinfo` do Python no Windows não traz o banco de fusos: precisa do pacote `tzdata` (já está nas dependências do backend); sem ele, `America/Sao_Paulo` não abre.
- A DLL do psycopg é bloqueada pelo Windows neste PC, por isso o driver do banco é o pg8000.
- O texto do OCR da matrícula fica guardado em `documentos.texto` e não é refeito: para ler de novo um PDF, é preciso um download novo (outra linha em `documentos`). Texto com menos de 500 caracteres não vai ao modelo e tira o documento da fila.
- O modelo local (Ollama, `qwen3:8b`, só CPU) é lento: minutos por documento. Por isso `ia analisar` lê no máximo 5 documentos por vez (`--limite`; a matrícula e o edital contam um cada). O Ollama roda com `RADAR_OLLAMA_NUM_CTX` (16384 tokens): o padrão dele, 2048, cortaria a matrícula em silêncio.
- Um edital pode ter vários lotes, e o mesmo edital é reaproveitado para vários imóveis: a ocupação lida por IA só vale se o número do imóvel aparece perto do trecho citado, e só a análise do edital vigente conta. Testes nunca chamam modelo nem Tesseract de verdade: usam dublês e os textos sintéticos de `backend/tests/ia_exemplos.py`.
