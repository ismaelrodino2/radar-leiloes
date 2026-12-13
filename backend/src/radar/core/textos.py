"""Textos que a CLI e o servidor MCP mostram igual."""

from radar.core.estado import EstadoImovel

NAO_VERIFICADO = (
    "Ocupação ainda não é verificada. Gravame, condomínio/tributos, fração ideal e o link da "
    "matrícula só são checados nos imóveis que a extensão já visitou."
)
ROTULO_ESTADO = {
    EstadoImovel.FORA_DO_FUNIL: "fora do funil",
    EstadoImovel.CABE_NO_CAIXA: "cabe no caixa, aguarda verificação",
    EstadoImovel.VERIFICADO: "verificado",
    EstadoImovel.RED_FLAG: "red flag",
    EstadoImovel.NAO_VERIFICADO: "não verificado",
    EstadoImovel.SAIU_DA_LISTA: "saiu da lista",
}
ROTULO_VERIFICACAO_ANTIGA = "verificação antiga"
MENSAGEM_BANCO = (
    "Não consegui usar o banco. Confira se ele está no ar (`docker compose up -d`, "
    "na raiz do repositório) e se as tabelas existem "
    "(`uv run python -m alembic upgrade head`, em backend/)."
)
