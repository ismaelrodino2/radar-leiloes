# Plano 24: MCP publicado, só para o autor

**Goal:** as mesmas 5 consultas do MCP respondem com o PC desligado, só para a conta do autor.

**Architecture:** o FastMCP Gateway (antes Horizon), no plano grátis, lê a `main` e roda `radar/mcp/hospedado.py`, que cria o mesmo servidor de `radar mcp`. O login é da hospedagem. O banco é o Neon, por um usuário que só lê as tabelas que as consultas usam.

**Spec:** `docs/superpowers/specs/2026-12-27-nuvem-design.md`, seções 6 e "O que ainda não se sabe".

## O que a pesquisa respondeu (27/12/2026)

- **Senha do banco:** a hospedagem guarda variáveis criptografadas, por ambiente, e as marcadas como sensíveis só podem ser escritas, nunca lidas de volta ([documentação](https://docs.horizon.prefect.io/environment-variables.md)). A dúvida que podia parar a etapa está resolvida.
- **Biblioteca:** a hospedagem roda também servidores do SDK oficial. Provado em container com 1 GB: as 5 ferramentas responderam por HTTP, com cerca de 180 MB de memória. `servidor.py` não precisa virar FastMCP, e o projeto não ganha dependência.
- **Forks:** PR de fork não gera prévia, então código de fora não roda com as variáveis.
- **Registro:** por padrão a hospedagem guarda, sem prazo, as perguntas e as **respostas** inteiras. As respostas mostram o caixa que sobra. Os dois registros são desligados antes da primeira consulta.

## Global Constraints

- Sem o login da hospedagem ligado, não publica.
- A senha do banco nunca aparece em tela, registro, argumento de comando ou commit. Quem cola é o autor.
- A variável vai só em **Production**: sem valor em Preview nem em Build.
- O MCP só lê: `radar.mcp` não importa nada que grava, coleta ou é da CLI.

## Tasks

### Task 1: Usuário do banco que só lê

**Files:** Create `adapters/banco/leitor.py`, `cli/leitor.py`; Test `tests/adapters/banco/test_leitor.py`, `tests/cli/test_leitor_cli.py`

**Produces:** `criar_leitor(engine: Engine, senha: str) -> None` e `radar leitor`, que cria o usuário `radar_leitor` (ou troca a senha dele) e grava a URL em `RADAR_MCP_DATABASE_URL` no `.env`, sem mostrar.

- [ ] Testes: as 5 ferramentas respondem com ele; não grava nem desligando o modo só leitura da sessão; não lê `envios`; rodar de novo troca a senha.
- O usuário lê `documentos` inteira, com o texto da matrícula: a avaliação confere nele os trechos citados pela IA. Nenhuma das 5 respostas devolve esse texto.

### Task 2: Entrada da hospedagem

**Files:** Create `mcp/hospedado.py`; Modify `adapters/banco/conexao.py`, `mcp/servidor.py`; Test `tests/mcp/test_hospedado.py`

**Produces:** `radar.mcp.hospedado:mcp`.

- [ ] Não abre conexão ao ser importado e não lê `.env`. Uma conexão por consulta (`criar_engine(..., sem_pool=True)`): a hospedagem congela o processo entre chamadas, e uma conexão guardada estaria morta.
- [ ] Horários sempre no fuso de São Paulo: a hospedagem roda em UTC.

### Task 3: Publicar

Passos com **[ok]** só depois do sim do autor.

- [ ] PR para a `main`. **[ok]**
- [ ] Criar o `radar_leitor` no Neon com `radar leitor`. **[ok]**
- [ ] O autor cria o servidor na hospedagem: repositório `radar-leiloes`, entrypoint `backend/src/radar/mcp/hospedado.py:mcp`, Requirements vazio (assim ela acha o `backend/uv.lock` e usa as versões exatas), **Authentication ligado**, variável `RADAR_DATABASE_URL` sensível e só em Production.
- [ ] Antes de consultar: desligar "Log MCP Requests" e "Log MCP Responses" em Settings, General, Data Controls.
- [ ] Provar que sem login o endereço recusa (401) e que as respostas são iguais às do MCP local.
- [ ] O autor adiciona o endereço no Claude como conector.

**Voltar atrás:** apagar o servidor na hospedagem e rodar `DROP OWNED BY radar_leitor; DROP ROLE radar_leitor;` no Neon. O MCP local não depende de nada disso.
