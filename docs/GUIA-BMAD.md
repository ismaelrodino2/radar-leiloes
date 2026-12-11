# Guia BMad para o Radar de Leilões

Este guia segue a documentação oficial do BMad **v7** (docs.bmad-method.org), conferida em 11/12/2026.
Muito tutorial na internet é da **v6**, com comandos como `workflow-init`, `create-prd`, `sprint-planning` e `dev-story`. **Esses comandos não existem mais.** Se achar um vídeo usando eles, ignore.

---

## 1. Os conceitos, em 2 minutos

**O que o BMad é:** um conjunto de *skills* (comandos `/` no Claude Code) que simulam um time de produto. Cada agente tem um papel e produz um documento. O próximo agente lê esse documento. A ideia é **planejar no papel antes de codar** e dar à IA um contexto pequeno e certeiro em cada etapa.

**O time:**

| Agente | Papel | Comando | O que entrega |
|---|---|---|---|
| **bmad** | Coordenador: diz o que fazer a seguir | `/bmad` | Orientação |
| **Mary** | Analista: esclarece a ideia | `/bmad-agent-analyst` | Brief, pesquisa, brainstorm |
| **John** | PM: define o quê e o porquê | `/bmad-agent-pm` | PRD (requisitos) |
| **Sally** | UX: como o usuário usa | `/bmad-agent-ux-designer` | `DESIGN.md`, `EXPERIENCE.md` |
| **Winston** | Arquiteto: decisões técnicas compartilhadas | `/bmad-agent-architect` | Documento de arquitetura |
| **Sofia** | Product Owner: fatia o trabalho | `/bmad-agent-po` | Épicos e stories (tickets) |
| **Amelia** | Dev: implementa e revisa | `/bmad-build`, `/bmad-code-review` | Código, testes, commit |

**Hierarquia do trabalho:**
- **Iniciativa:** o projeto todo, o "Radar de Leilões".
- **Épico:** um bloco grande, como "Coleta da Caixa" ou "Painel web".
- **Story:** uma entrega pequena, de uns 500 linhas no máximo, que cabe em **uma sessão** de chat.

Tudo que os agentes escrevem vai para a pasta `_bmad-output/`.

**As 4 regras de ouro:**
1. **Chat novo para cada etapa.** Ao terminar uma etapa, abra uma sessão nova do Claude Code nesta pasta. Chat longo mistura contexto e piora a qualidade. Quando o BMad disser "Start a fresh chat", obedeça.
2. **Perdido? Pergunte.** `/bmad What's next?` lê os arquivos do projeto e diz o próximo passo.
3. **Leia o que ele escreveu.** Os agentes marcam `[ASSUMPTION]` e perguntas em aberto nos documentos. O próximo agente trata o que está escrito como decisão tomada, então revise antes de seguir.
4. **Git limpo antes de buildar.** O `/bmad-build` exige que não haja mudanças pendentes. Faça commit de cada etapa.

---

## 2. As etapas deste projeto

Os textos entre aspas são sugestões. Os agentes fazem perguntas diferentes a cada vez, então responda com o que você sabe e use o [contexto do projeto](contexto-projeto.md) como fonte.

### Etapa 0: Instalação (feita junto com o Claude)
- A pasta `radar-leiloes/` foi criada como repositório git, com `.gitignore` e `docs/contexto-projeto.md`.
- O instalador do BMad rodou com `npx bmad-method install -m method -t claude-code -y` e instalou a **versão 7.2.1** (módulos Core Tools e Method) para o Claude Code.
- As skills ficam em `.claude/skills/`.

### Etapa 1: Setup (chat novo)
1. No app do Claude, abra uma **sessão nova** com a pasta `radar-leiloes` como pasta de trabalho.
2. Digite `/bmad setup` e aceite as configurações sugeridas. Se ele oferecer o tour, aceite: é rápido e ensina bastante.
3. Digite `/bmad-project-context` e diga a ele: "leia `docs/contexto-projeto.md`; regras importantes: o repositório é público, material do curso nunca entra, e o produto nunca dá lance nem faz login pelo usuário". Ele vai propor um bloco no `AGENTS.md`. Revise e aprove.
4. Faça o commit: `git add -A` e depois `git commit -m "chore: setup BMad"`.

### Etapa 2: Iniciativa e Brief, com a Mary (chat novo)
- Comece a iniciativa com `/bmad Start a new initiative called radar-leiloes.`
- Depois chame a Mary: `/bmad-agent-analyst Quero um brief para este produto. Leia docs/contexto-projeto.md.`
- Responda às perguntas dela. Quando estiver bom, diga "Make it final."
- 💡 **Para aprender:** se quiser explorar ideias antes, `/bmad-brainstorming` faz um brainstorm guiado. Um bom tema é "como diferenciar de agregadores de leilão que já existem".

### Etapa 3: PRD, com o John (chat novo)
- Digite `/bmad-agent-pm Construa o PRD a partir do brief e de docs/contexto-projeto.md. Foque na fase 1 (MVP sem IA), mas registre as fases 2 a 4 como roadmap.`
- O modo padrão é uma conversa. Se ele oferecer o modo **step-by-step**, aceite: é o melhor para aprender.
- Saída: `prd-radar-leiloes/prd-radar-leiloes.md`. Leia tudo e cace os `[ASSUMPTION]`.

### Etapa 4: UX, com a Sally (chat novo)
- Digite `/bmad-agent-ux-designer Desenhe a experiência do painel: lista de oportunidades com filtros, detalhe do imóvel com a conta do caixa necessário e as red flags, e a página de preferências.`
- Saída: `DESIGN.md` e `EXPERIENCE.md`.

### Etapa 5: Fatiar em épicos, com a Sofia (chat novo)
- Digite `/bmad-agent-po Escreva e fatie a iniciativa em épicos usando o PRD e a UX.`
- Uma sugestão de épicos para o MVP, mas deixe ela propor e compare com isto:
  1. Fundação: monorepo, Docker, CI, Postgres e Alembic.
  2. Coleta da Caixa: CSV, histórico e página de detalhe.
  3. Regras: funil, caixa necessário e red flags.
  4. API: FastAPI com contrato OpenAPI.
  5. Painel Next.js.
  6. Notificação e agendamento.

### Etapa 6: Arquitetura, com o Winston (chat novo)
- Digite `/bmad-agent-architect Resolva as decisões que os épicos compartilham.`
- **Nesta etapa, a stack do projeto vira decisão registrada.** Peça para ele cobrir o que a seção 6 do contexto já decidiu e o que falta:
  - contrato entre FastAPI e Next.js: como gerar os tipos TypeScript a partir do OpenAPI;
  - padrão de nomes no JSON (`snake_case` ou `camelCase`);
  - estrutura de pastas do monorepo;
  - como rodar tudo localmente.
- Se a revisão automática dele demorar demais, você pode dizer "skip the reviewer gate".

### Etapa 7: Juntar tudo, com a Sofia (chat novo)
- Digite `/bmad-agent-po adopt the design and architecture`. Ela liga a UX e a arquitetura aos épicos.

### Etapa 8: Para cada épico, um ciclo
Repita estes passos para cada épico, um de cada vez:

1. **Refinar e planejar as stories** (chat novo):
   - `/bmad-agent-po refine the <nome> epic`
   - `/bmad-agent-po plan the <nome> epic's stories`
2. **Construir uma story** (**chat novo por story**):
   - Digite `/bmad-build`, que pega a próxima story pronta.
   - Antes de codar, ele mostra um plano com três opções: **Approve and continue**, **Approve and stop** ou **Review plan**.
   - 💡 **Para aprender Python:** use **Review plan** e pergunte o porquê de cada escolha. No fim, peça "me explica esse código linha a linha".
3. **Revisar** (chat novo): `/bmad-code-review` apontando para o branch ou commit.
4. **Fechar o épico**, depois que todas as stories estiverem prontas:
   - `/bmad-agent-dev run the retrospective on the <nome> epic`
   - depois `/bmad-agent-po close the <nome> epic`

A story fica em `built` até **você** marcar como concluída. Para desfazer o último build, use `git revert HEAD`.

---

## 3. Dicas para tirar o máximo como aprendizado
- **Não pule a leitura dos documentos.** O valor do BMad está em você entender e decidir, não em apertar "aprovar".
- **Faça commit no fim de cada etapa.** O histórico do git vira a história do projeto no portfólio.
- **Discorde dos agentes.** Se o John colocar no MVP algo que é da fase 2, mande tirar. Você é o dono do produto.
- **O BMad não substitui aprender Python.** Peça explicações sempre que aparecer algo novo, como `async`, decorators, Pydantic ou injeção de dependência no FastAPI.
- **Atualizar o BMad:** `npx bmad-method update` no terminal e depois `/bmad setup` no chat.
- **Dúvida sobre o próprio BMad:** pergunte ao `/bmad`. Ele é o "help" oficial.
