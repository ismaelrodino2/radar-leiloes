# Radar de Leilões: contexto do projeto

Este documento é a entrada para o planejamento (brief, PRD, arquitetura). Ele resume a ideia e as decisões já tomadas, além dos fatos já verificados.

## 1. Problema
Quem quer comprar imóvel em leilão precisa olhar dezenas de sites todo dia e ler editais e matrículas para descobrir se uma oportunidade cabe no bolso e se tem armadilha. Isso toma horas. Fazer o mesmo com um agente de IA navegando nos sites funciona, mas gasta muitos tokens por dia.

## 2. Ideia
Um "radar" que roda sozinho todo dia em quatro passos:
1. Coleta imóveis de fontes públicas de leilão e venda direta.
2. Passa tudo por um funil **determinístico** (código, sem IA). Os filtros são faixa de preço, desconto mínimo, cidade, se aceita financiamento e, principalmente, se **o caixa que o usuário tem cobre o caixa necessário**: entrada, ITBI, registro, comissão do leiloeiro e o risco de dívidas de condomínio e IPTU.
3. Usa IA **só nos poucos imóveis que sobraram**: lê a matrícula ou o edital em PDF, extrai os dados para um formato estruturado e aponta red flags.
4. Avisa o usuário das novidades: imóvel novo, queda de preço, red flag.

Princípio central: **código faz o trabalho pesado e a IA entra só onde é insubstituível**, com modelo barato ou local. O custo por dia deve ficar perto de zero token.

## 3. Usuário
- **Agora:** eu mesmo. Investidor iniciante em leilões no RS, com pouco caixa (cerca de R$ 20 mil) e aberto a financiar imóveis de R$ 100 a 200 mil.
- **Futuro:** pode virar SaaS para outras pessoas que compram em leilão.

## 4. Fonte inicial (verificada em 10/12/2026)
Tudo abaixo é acessível por HTTP simples, sem login e sem captcha:
- **CSV oficial da Caixa por estado:** https://venda-imoveis.caixa.gov.br/sistema/download-lista.asp. Traz preço, avaliação, desconto, modalidade, cidade, bairro e link. Em Porto Alegre eram 402 imóveis.
- **Página de detalhe:** `https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=<id>`. Traz em texto as formas de pagamento (recursos próprios, SBPE, FGTS), as regras de quem paga condomínio e tributos (regra dos 10% da avaliação) e avisos como "gravame/penhora/indisponibilidade averbada na matrícula". O HTML usa encoding latino.
- **Matrícula em PDF:** `https://venda-imoveis.caixa.gov.br/editais/matricula/<UF>/<id>.pdf`. É **escaneada** (só imagem): no teste foram 6 páginas e cerca de 2,5 MB, então precisa de OCR.
- A matrícula disponibilizada pode estar desatualizada. O produto deve recomendar tirar uma atualizada no cartório (RI Digital) antes de arrematar.

Fontes futuras: sites de leiloeiros (judicial e extrajudicial). Vários rodam nas mesmas plataformas por trás, então a ideia é um conector por plataforma. Alguns sites têm proteção anti-robô.

## 5. Regras de negócio (resumo, em palavras próprias)
- **Modalidades da Caixa:** Venda Direta Online (a primeira proposta válida leva), Venda Online (disputa por alguns dias), Licitação Aberta e Leilão SFI (em geral à vista, com comissão de leiloeiro).
- **Caixa necessário:** entrada (depende do percentual financiado) + ITBI (alíquota municipal; em Porto Alegre há alíquota menor sobre a parte financiada, a confirmar) + registro e taxas + comissão (zero nas vendas online da Caixa) + reserva para dívidas (até 10% da avaliação) + reserva para cerca de 12 meses de custos de manutenção.
- **Red flags típicas:** imóvel ocupado (custo e tempo de desocupação), gravame/penhora/indisponibilidade na matrícula, dívidas acima do limite, fração ideal ou nua propriedade, apartamento sem vaga (pouca liquidez), matrícula desatualizada.
- **Liquidez e desconto:** o desconto só vale comparado com o valor de mercado real, não só com a avaliação do banco.

## 6. Decisões técnicas já tomadas
- **Monorepo:** `backend/` em Python e `frontend/` em Next.js.
- **Backend:** Python com `uv`, `ruff`, `mypy`, `pytest` e `pre-commit`; FastAPI; Pydantic v2; SQLAlchemy 2.0 com Alembic; PostgreSQL; `pydantic-settings`; Typer para a CLI.
- **Arquitetura em camadas:**
  - `core` (domínio e regras puras, sem framework);
  - `adapters` (fontes de dados, banco, notificação, IA);
  - `api` (FastAPI).
- **Frontend:** Next.js com TypeScript, Tailwind CSS e shadcn/ui, consumindo a API do FastAPI (contrato via OpenAPI).
- **Infra:** Docker Compose (Postgres, API, frontend) e GitHub Actions (lint, tipos, testes).
- **Coleta:** `httpx` com `selectolax` ou BeautifulSoup. Playwright só quando um site exigir. Rate limit e User-Agent identificável.
- **Notificação:** interface trocável. Primeiro e-mail diário e painel web. Depois web push, e WhatsApp só pela API oficial da Meta quando houver usuários pagantes. Sem Telegram.
- **IA (fase 2):**
  - OCR local com Tesseract em português.
  - LangChain só na camada de modelo (`init_chat_model` + saída estruturada em Pydantic), atrás de uma interface própria `DocumentAnalyzer`.
  - LangGraph no fluxo de análise de documento: OCR, extração, checagem de confiança e, se precisar, um modelo mais forte.
  - Ollama local como padrão (a máquina é Windows com 16 GB de RAM, CPU apenas) e API como reforço.
  - LangSmith para tracing e evals, comparando Ollama com a API em custo, tempo e acerto.
- **Futuro:** pgvector para RAG e um chat no painel com agente que consulta o banco como ferramenta. MCP expondo o banco de oportunidades.

## 7. Fases
1. **MVP sem IA:** coleta da Caixa (RS), histórico, funil, cálculo de caixa, red flags por regra, download das matrículas filtradas, painel Next.js, e-mail diário e execução agendada.
2. **IA nos documentos:** OCR, extração estruturada, red flags sobre o extraído e avaliação Ollama vs API.
3. **Mais fontes:** conectores de leiloeiros.
4. **SaaS:** login, multiusuário, deploy, notificações push e WhatsApp.

## 8. Restrições e limites
- **Nunca** dar lance, se habilitar, pagar, aceitar termos ou preencher login por conta do usuário. O produto só pesquisa e analisa.
- O produto é estudo e triagem, **não** é assessoria jurídica nem financeira, e precisa dizer isso.
- **Nunca inventar dado de imóvel:** tudo exibido vem da fonte.
- O repositório será **público** (portfólio). As regras foram inspiradas num curso pago e estão escritas com palavras próprias. Nenhum material do curso (transcrições, apostilas) entra no repositório.
- O código deve ter nível profissional: testes nas regras de negócio, tipagem, CI e um README que conte o problema, a arquitetura e as decisões técnicas.

## 9. Objetivos pessoais
- Aprender Python (nunca usei) e aplicar conceitos de engenharia de IA.
- Aprender a usar o Superpowers (brainstorming, planos, TDD e subagentes) para organizar o trabalho com IA.
- Ter um projeto de portfólio com stack de mercado.
