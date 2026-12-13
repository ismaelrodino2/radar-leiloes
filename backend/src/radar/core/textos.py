"""Textos que a CLI e o servidor MCP mostram igual."""

NAO_VERIFICADO = "Gravame, condomínio/tributos, matrícula e ocupação ainda não são verificados."
MENSAGEM_BANCO = (
    "Não consegui usar o banco. Confira se ele está no ar (`docker compose up -d`, "
    "na raiz do repositório) e se as tabelas existem "
    "(`uv run python -m alembic upgrade head`, em backend/)."
)
