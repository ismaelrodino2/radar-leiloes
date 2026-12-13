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
- `mcp`: sobe o servidor MCP, só de leitura, por stdio (veja a seção abaixo). Quem inicia é o assistente, não você.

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

## Agendar a coleta

Para rodar 4 vezes por dia (00:00, 06:00, 12:00 e 18:00), na raiz do repositório:

```powershell
powershell -ExecutionPolicy Bypass -File backend\scripts\agendar-coleta.ps1
```

Para remover: `Unregister-ScheduledTask -TaskName 'radar-leiloes coletar'`

O que precisa estar ligado: o Docker Desktop (configure para iniciar com o Windows) e você logado, porque a tarefa só roda com o usuário logado. Se o PC estava desligado num horário, a tarefa roda quando ele ligar. Ela também roda com o notebook na bateria, e é encerrada se passar de 30 minutos.

O log fica em `dados/logs/coleta.log`.
