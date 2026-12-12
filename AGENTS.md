## radar-leiloes

Radar que coleta imóveis de leilão e de venda direta, começando pelo CSV da Caixa no RS. Ele filtra tudo com regras determinísticas e só depois usa IA nos poucos imóveis que sobram. É um monorepo planejado, com `backend/` em Python (FastAPI) e `frontend/` em Next.js, e ainda não tem código. As decisões de produto, as regras de negócio e a stack estão em `docs/contexto-projeto.md`. O trabalho é organizado com o plugin Superpowers: specs em `docs/superpowers/specs/` e planos em `docs/superpowers/plans/`.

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

- Backend (rodar em `backend/`): `uv sync`, `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests` e `uv run radar funil [--arquivo CAMINHO]` (baixa o CSV da Caixa para `dados/caixa/` e lista quem passa na etapa 1; as preferências ficam em `backend/preferencias.toml`).
- TODO, porque ainda não existem: frontend/extensão (Next.js com TypeScript), Postgres via Docker Compose, `pre-commit` e CI. Os comandos reais serão confirmados quando existirem.

## Convenções que diferem do padrão

- Nomes de branch e mensagens de commit em inglês. Código, docs e nomes do domínio seguem em português.
- Desenvolvimento com TDD: primeiro o teste, visto falhando, depois o código mínimo que o faz passar. Vale para backend e frontend.
- `core` (domínio e regras) não importa framework, banco, HTTP nem IA. O I/O fica em `adapters` e o HTTP em `api`.
- O funil é código determinístico. A IA roda só sobre imóveis que passaram no funil, nunca sobre a lista inteira.
- LangChain só na camada de modelo, atrás da interface `DocumentAnalyzer`. Nenhum outro módulo importa LangChain.
- Coleta com `httpx` mais um parser de HTML, sempre com rate limit e User-Agent identificável. Playwright só quando o site exigir.
- A notificação fica atrás de uma interface trocável. WhatsApp só pela API oficial da Meta, nunca Telegram.

## Armadilhas conhecidas

- O HTML de detalhe da Caixa vem em encoding latino. Decodifique explicitamente em vez de assumir UTF-8.
- A matrícula em PDF da Caixa é escaneada, só imagem. Extrair o texto direto devolve vazio, então use OCR (Tesseract em português).
- O CSV real da Caixa começa com uma linha em branco antes do título (o leitor já trata isso).
- Baixar o CSV duas vezes seguidas, em pouco tempo, devolveu um redirecionamento HTTP 302 (provável bloqueio anti-robô). Evite downloads repetidos e, ao testar, use `--arquivo` com o arquivo já salvo.

