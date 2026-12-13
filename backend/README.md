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

## Agendar a coleta

Para rodar 4 vezes por dia (00:00, 06:00, 12:00 e 18:00), na raiz do repositório:

```powershell
powershell -ExecutionPolicy Bypass -File backend\scripts\agendar-coleta.ps1
```

Para remover: `Unregister-ScheduledTask -TaskName 'radar-leiloes coletar'`

O que precisa estar ligado: o Docker Desktop (configure para iniciar com o Windows) e você logado, porque a tarefa só roda com o usuário logado. Se o PC estava desligado num horário, a tarefa roda quando ele ligar. Ela também roda com o notebook na bateria, e é encerrada se passar de 30 minutos.

O log fica em `dados/logs/coleta.log`.
